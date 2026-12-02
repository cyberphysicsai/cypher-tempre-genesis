<?php
declare(strict_types=1);

// Browser-blocked providers only. This endpoint has no stored or shared credentials.
ini_set('display_errors', '0');
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');
header('X-Content-Type-Options: nosniff');

function fail_request(int $status, string $message): never
{
    http_response_code($status);
    echo json_encode(['error' => ['message' => $message]], JSON_THROW_ON_ERROR);
    exit;
}

if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'POST') {
    header('Allow: POST');
    fail_request(405, 'Use POST for the selected provider.');
}
if (!in_array($_SERVER['HTTP_ORIGIN'] ?? '', ['https://cyphertempre.ai', 'https://www.cyphertempre.ai'], true)
    || (isset($_SERVER['HTTP_SEC_FETCH_SITE']) && $_SERVER['HTTP_SEC_FETCH_SITE'] !== 'same-origin')) {
    fail_request(403, 'Open ChainChat on cyphertempre.ai.');
}
if (!str_starts_with(strtolower($_SERVER['CONTENT_TYPE'] ?? ''), 'application/json')) {
    fail_request(415, 'Use an application/json request.');
}

$destinations = [
    'opencode-go:openai' => 'https://opencode.ai/inference/go/openai/v1/chat/completions',
    'opencode-go:responses' => 'https://opencode.ai/inference/go/openai/v1/responses',
    'opencode-console:openai' => 'https://opencode.ai/inference/openai/v1/chat/completions',
    'opencode-console:responses' => 'https://opencode.ai/inference/openai/v1/responses',
    'venice:openai' => 'https://api.venice.ai/api/v1/chat/completions',
];
$provider = $_SERVER['HTTP_X_CHAINCHAT_UPSTREAM'] ?? '';
$protocol = $_SERVER['HTTP_X_CHAINCHAT_PROTOCOL'] ?? '';
$url = $destinations[$provider . ':' . $protocol] ?? null;
if ($url === null) {
    fail_request(400, 'Unsupported provider route.');
}
$key = $_SERVER['HTTP_X_CHAINCHAT_KEY'] ?? '';
if (!preg_match('~\A[\x21-\x7e]{5,1024}\z~D', $key)) {
    fail_request(401, 'Supply your own provider key.');
}
$requestLimit = 2 * 1024 * 1024;
if ((int) ($_SERVER['CONTENT_LENGTH'] ?? 0) > $requestLimit) {
    fail_request(413, 'The provider request is too large.');
}
$body = file_get_contents('php://input', false, null, 0, $requestLimit + 1);
if ($body === false || strlen($body) > $requestLimit) {
    fail_request(413, 'The provider request is too large.');
}
try {
    $payload = json_decode($body, false, 48, JSON_THROW_ON_ERROR);
} catch (JsonException $error) {
    fail_request(400, 'Invalid provider JSON.');
}
$input = $protocol === 'responses' ? ($payload->input ?? null) : ($payload->messages ?? null);
if (!is_object($payload) || !is_string($payload->model ?? null)
    || !preg_match('~\A[a-zA-Z0-9][a-zA-Z0-9_:@./+-]{0,179}\z~D', $payload->model)
    || !is_array($input) || count($input) < 1 || count($input) > 128
    || (isset($payload->stream) && $payload->stream !== false)) {
    fail_request(400, 'Invalid provider request fields.');
}
if (!function_exists('curl_init')) {
    fail_request(503, 'The provider connection is unavailable.');
}

$headers = [
    'Authorization: Bearer ' . $key,
    'Content-Type: application/json',
    'Accept: application/json',
];
if ($provider !== 'venice') {
    $session = $_SERVER['HTTP_X_OPENCODE_SESSION'] ?? '';
    if (!preg_match('~\A[a-zA-Z0-9_-]{8,96}\z~D', $session)) {
        fail_request(400, 'A valid OpenCode session is required.');
    }
    $headers[] = 'X-OpenCode-Session: ' . $session;
}

$response = '';
$cap = 4 * 1024 * 1024;
$curl = curl_init($url);
curl_setopt_array($curl, [
    CURLOPT_POST => true,
    CURLOPT_POSTFIELDS => $body,
    CURLOPT_HTTPHEADER => $headers,
    CURLOPT_CONNECTTIMEOUT => 10,
    CURLOPT_TIMEOUT => 90,
    CURLOPT_FOLLOWLOCATION => false,
    CURLOPT_SSL_VERIFYPEER => true,
    CURLOPT_SSL_VERIFYHOST => 2,
    CURLOPT_WRITEFUNCTION => static function ($handle, string $chunk) use (&$response, $cap): int {
        if (strlen($response) + strlen($chunk) > $cap) {
            return 0;
        }
        $response .= $chunk;
        return strlen($chunk);
    },
]);
if (defined('CURLOPT_PROTOCOLS_STR')) {
    curl_setopt($curl, CURLOPT_PROTOCOLS_STR, 'https');
} else {
    curl_setopt($curl, CURLOPT_PROTOCOLS, CURLPROTO_HTTPS);
}
$result = curl_exec($curl);
$status = curl_getinfo($curl, CURLINFO_RESPONSE_CODE);
unset($curl, $headers, $body, $key);
if ($result === false || $status < 200 || $status >= 600) {
    fail_request(502, 'The selected provider could not be reached.');
}
if ($status >= 400) {
    fail_request($status, 'The selected provider rejected this request.');
}
if ($status >= 300 || $response === '') {
    fail_request(502, 'The selected provider returned an unexpected response.');
}
try {
    $decoded = json_decode($response, false, 96, JSON_THROW_ON_ERROR);
    if (!is_object($decoded)) {
        fail_request(502, 'The selected provider returned an unexpected response.');
    }
} catch (JsonException $error) {
    fail_request(502, 'The selected provider returned unreadable JSON.');
}
echo $response;
