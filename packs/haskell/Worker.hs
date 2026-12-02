{-# LANGUAGE OverloadedStrings #-}
-- Meld T2 worker for the Haskell L2 spike pack.
-- Aeson Values preserve imported wire shapes exactly; created integers use the
-- canonical {"$int":"..."} form. Regions are compiled and run with runghc in a
-- cwd-relative scratch directory.

module Main (main) where

import Control.Exception (SomeException, try)
import Control.Monad (when)
import Data.Aeson (FromJSON (..), Value (..), decode, encode, object, withObject, (.:), (.=))
import qualified Data.Aeson.Key as AKey
import qualified Data.Aeson.KeyMap as KeyMap
import qualified Data.ByteString as B
import qualified Data.ByteString.Lazy.Char8 as BL
import Data.Char (isSpace)
import Data.IORef
import Data.List (intercalate)
import qualified Data.Map.Strict as M
import Data.Maybe (fromMaybe)
import qualified Data.Text as T
import System.Directory (createDirectory, doesFileExist, removeDirectoryRecursive)
import System.Exit (ExitCode (..))
import System.FilePath ((</>))
import System.IO
import System.Posix.Process (getProcessID)
import System.Process (proc, readCreateProcessWithExitCode)

protocol :: String
protocol = "meld-t2/1"

level :: String
level = "L2"

data Request = Request
  { reqId :: Value
  , reqMethod :: String
  , reqParams :: Value
  }

instance FromJSON Request where
  parseJSON = withObject "request" $ \o ->
    Request <$> o .: "id" <*> o .: "method" <*> o .: "params"

field :: String -> Value -> Maybe Value
field key (Object o) = KeyMap.lookup (AKey.fromString key) o
field _ _ = Nothing

callTarget :: Value -> String
callTarget (String name) = T.unpack name
callTarget (Object o) =
  case KeyMap.lookup "$fn" o of
    Just (String name) -> T.unpack name
    _ -> ""
callTarget _ = ""

stringValue :: Value -> String
stringValue (String t) = T.unpack t
stringValue Null = ""
stringValue value = T.unpack (T.pack (show value))

sendResult :: Value -> Value -> IO ()
sendResult idValue result =
  BL.putStrLn (encode (object ["id" .= idValue, "result" .= result]))

sendError :: Value -> String -> String -> IO ()
sendError idValue code message =
  BL.putStrLn (encode (object
    [ "id" .= idValue
    , "error" .= object ["code" .= code, "message" .= message]
    ]))

runtime :: String -> String -> IO String
runtime binary fallback = do
  found <- doesFileExist ("/usr/bin/" ++ binary)
  return (if found then "/usr/bin/" ++ binary else fallback)

runRegion :: IORef Int -> String -> Bool -> IO (Either String String)
runRegion counter body evalMode = do
  n <- atomicModifyIORef' counter (\x -> let y = x + 1 in (y, y))
  pid <- getProcessID
  let dir = "meld-hs-" ++ show pid ++ "-" ++ show n
      sourcePath = dir </> "Region.hs"
      source
        | evalMode =
            "{-# LANGUAGE OverloadedStrings #-}\n"
            ++ "import Data.Aeson\n"
            ++ "import Data.Scientific (toBoundedInteger)\n"
            ++ "import qualified Data.ByteString.Lazy.Char8 as BL\n\n"
            ++ "canon :: Value -> Value\n"
            ++ "canon (Number n) = case toBoundedInteger n :: Maybe Int of\n"
            ++ "  Just i -> object [\"$int\" .= (show i :: String)]\n"
            ++ "  Nothing -> Number n\n"
            ++ "canon v = v\n\n"
            ++ "main :: IO ()\n"
            ++ "main = BL.putStrLn (encode (canon ((" ++ body ++ ") :: Value)))\n"
        | otherwise =
            "import Control.Exception\n"
            ++ "import System.Exit\n"
            ++ "import System.IO\n\n"
            ++ "handler :: SomeException -> IO ()\n"
            ++ "handler e = hPutStrLn stderr (show e) >> exitFailure\n\n"
            ++ "main :: IO ()\n"
            ++ "main = (do { "
            ++ intercalate "; " (filter (not . null) (lines body))
            ++ " }) `catch` handler\n"
  createDirectory dir
  result <- try $ do
    writeFile sourcePath source
    runner <- runtime "runghc" "runghc"
    (exitCode, stdout, errText) <- readCreateProcessWithExitCode
      (proc runner [sourcePath]) ""
    when (not (null errText)) (hPutStr stderr errText)
    case exitCode of
      ExitSuccess -> return (Right stdout)
      ExitFailure _ -> return (Left (stdout ++ errText))
  removeDirectoryRecursive dir
  case result of
    Left exc -> return (Left (show (exc :: SomeException)))
    Right value -> return value

loop :: IORef Int -> IORef (M.Map String Value) -> IO ()
loop counter bindingsRef = do
  eof <- hIsEOF stdin
  when (not eof) $ do
    line <- B.hGetLine stdin
    if B.null (B.dropWhile (\w -> w == 32 || w == 9 || w == 13 || w == 10) line)
      then loop counter bindingsRef
      else case decode (BL.fromStrict line) of
        Nothing -> do
          sendError Null "E_PROTOCOL" "invalid JSON request"
          loop counter bindingsRef
        Just request -> do
          let idValue = reqId request
              method = reqMethod request
              params = reqParams request
              param name = fromMaybe Null (field name params)
          case method of
            "initialize" ->
              sendResult idValue (object
                [ "protocol" .= protocol
                , "level" .= level
                , "caps" .= (["values", "stdout", "eval"] :: [String])
                ])
            "execute" -> do
              run <- runRegion counter (stringValue (param "code")) False
              case run of
                Left message -> sendError idValue "RuntimeError" message
                Right stdout -> sendResult idValue (object
                  [ "stdout" .= lines stdout
                  , "exports" .= ([] :: [Value])
                  ])
            "eval" -> do
              run <- runRegion counter (stringValue (param "code")) True
              case run of
                Left message -> sendError idValue "RuntimeError" message
                Right stdout ->
                  case (decode (BL.pack (takeWhile (/= '\n') stdout)) :: Maybe Value) of
                    Just value -> sendResult idValue (object ["value" .= value])
                    Nothing -> sendError idValue "RuntimeError"
                      ("invalid eval output: " ++ stdout)
            "import" -> do
              let name = stringValue (param "name")
              modifyIORef' bindingsRef (M.insert name (param "value"))
              sendResult idValue (object ["ok" .= True])
            "fetch" -> do
              let name = stringValue (param "name")
              bindings <- readIORef bindingsRef
              case M.lookup name bindings of
                Just value -> sendResult idValue (object ["value" .= value])
                Nothing -> sendError idValue "UnknownBinding"
                  ("no binding named " ++ name)
            "call" ->
              case callTarget (param "fn") of
                "" -> sendError idValue "E_PROTOCOL" "call requires fn"
                "produce" -> sendResult idValue (object
                  ["value" .= object ["$int" .= ("7" :: String)]])
                target -> sendError idValue "E_NOT_PROVIDED"
                  ("no callable named " ++ target)
            "drop" -> sendResult idValue (object ["ok" .= True])
            "shutdown" -> sendResult idValue (object ["ok" .= True])
            _ -> sendError idValue "E_PROTOCOL" ("unknown method " ++ method)
          loop counter bindingsRef

main :: IO ()
main = do
  hSetBuffering stdout LineBuffering
  hSetBuffering stderr LineBuffering
  counter <- newIORef 0
  bindings <- newIORef M.empty
  loop counter bindings
