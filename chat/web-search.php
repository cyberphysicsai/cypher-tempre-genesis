<?php
declare(strict_types=1);

// Forward one public search query to the fixed Brave endpoint.
ini_set('display_errors', '0');
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');
header('X-Content-Type-Options: nosniff');

function search_error(int $status, string $message): never
{
    http_response_code($status);
    echo json_encode(['error' => ['message' => $message]], JSON_THROW_ON_ERROR);
    exit;
}

if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'POST') {
    header('Allow: POST');
    search_error(405, 'Use POST for public web search.');
}
if (!in_array($_SERVER['HTTP_ORIGIN'] ?? '', ['https://cyphertempre.ai', 'https://www.cyphertempre.ai'], true)
    || (isset($_SERVER['HTTP_SEC_FETCH_SITE']) && $_SERVER['HTTP_SEC_FETCH_SITE'] !== 'same-origin')) {
    search_error(403, 'Open ChainChat on cyphertempre.ai.');
}
if (strtolower(trim(explode(';', $_SERVER['CONTENT_TYPE'] ?? '', 2)[0])) !== 'application/json') {
    search_error(415, 'Use an application/json request.');
}

$key = $_SERVER['HTTP_X_CHAINCHAT_SEARCH_KEY'] ?? '';
if (!preg_match('~\A[\x21-\x7e]{5,1024}\z~D', $key)) {
    search_error(401, 'Supply your own Brave Search API key.');
}
$requestLimit = 4096;
if ((int) ($_SERVER['CONTENT_LENGTH'] ?? 0) > $requestLimit) {
    search_error(413, 'The search request is too large.');
}
$body = file_get_contents('php://input', false, null, 0, $requestLimit + 1);
if ($body === false || strlen($body) > $requestLimit) {
    search_error(413, 'The search request is too large.');
}
try {
    $request = json_decode($body, true, 8, JSON_THROW_ON_ERROR);
} catch (JsonException $error) {
    search_error(400, 'Invalid search JSON.');
}
$query = is_array($request) && array_keys($request) === ['query'] && is_string($request['query'])
    ? trim($request['query']) : '';
if (!preg_match('~\A[^\x00-\x1f\x7f]{1,400}\z~uD', $query) || str_contains($query, $key)) {
    search_error(400, 'Enter a public web search query of 400 characters or fewer.');
}
if (!function_exists('curl_init')) {
    search_error(503, 'Web search is unavailable.');
}

$url = 'https://api.search.brave.com/res/v1/llm/context?' . http_build_query([
    'q' => $query,
    'maximum_number_of_urls' => 4,
    'maximum_number_of_tokens' => 2048,
    'maximum_number_of_tokens_per_url' => 1024,
    'enable_source_metadata' => 'true',
], '', '&', PHP_QUERY_RFC3986);
$response = '';
$responseLimit = 256 * 1024;
$handle = curl_init($url);
curl_setopt_array($handle, [
    CURLOPT_HTTPHEADER => ['Accept: application/json', 'X-Subscription-Token: ' . $key],
    CURLOPT_CONNECTTIMEOUT => 5,
    CURLOPT_TIMEOUT => 15,
    CURLOPT_FOLLOWLOCATION => false,
    CURLOPT_SSL_VERIFYPEER => true,
    CURLOPT_SSL_VERIFYHOST => 2,
    CURLOPT_WRITEFUNCTION => static function ($handle, string $chunk) use (&$response, $responseLimit): int {
        if (strlen($response) + strlen($chunk) > $responseLimit) {
            return 0;
        }
        $response .= $chunk;
        return strlen($chunk);
    },
]);
if (defined('CURLOPT_PROTOCOLS_STR')) {
    curl_setopt($handle, CURLOPT_PROTOCOLS_STR, 'https');
} else {
    curl_setopt($handle, CURLOPT_PROTOCOLS, CURLPROTO_HTTPS);
}
$result = curl_exec($handle);
$status = curl_getinfo($handle, CURLINFO_RESPONSE_CODE);
unset($handle, $key, $request, $body);
if ($result === false) {
    search_error(502, 'Brave Search could not be reached.');
}
if (in_array($status, [401, 403, 429], true)) {
    search_error($status, 'Brave Search declined the request. Check your key, plan, or usage limit.');
}
if ($status !== 200) {
    search_error(502, 'Brave Search returned an unexpected response.');
}
try {
    $data = json_decode($response, true, 32, JSON_THROW_ON_ERROR);
} catch (JsonException $error) {
    search_error(502, 'Brave Search returned unreadable data.');
}
$results = $data['grounding']['generic'] ?? null;
if (!is_array($results)) {
    search_error(502, 'Brave Search returned unreadable data.');
}

function clip_text(string $value, int $bytes): string
{
    $value = substr(trim($value), 0, $bytes);
    while ($value !== '' && preg_match('//u', $value) !== 1) {
        $value = substr($value, 0, -1);
    }
    return $value;
}

$sources = [];
foreach ($results as $row) {
    $sourceUrl = $row['url'] ?? null;
    $title = $row['title'] ?? null;
    $snippets = $row['snippets'] ?? null;
    if (!is_string($sourceUrl) || strlen($sourceUrl) > 2048 || filter_var($sourceUrl, FILTER_VALIDATE_URL) === false
        || !is_string($title) || !is_array($snippets) || isset($sources[$sourceUrl])) {
        continue;
    }
    $parts = parse_url($sourceUrl);
    if ($parts === false || !in_array(strtolower($parts['scheme'] ?? ''), ['https', 'http'], true)
        || empty($parts['host']) || isset($parts['user']) || isset($parts['pass'])) {
        continue;
    }
    $excerpts = [];
    foreach ($snippets as $snippet) {
        if (is_string($snippet) && ($snippet = clip_text($snippet, 1400)) !== '') {
            $excerpts[] = $snippet;
        }
        if (count($excerpts) === 3) {
            break;
        }
    }
    if ($excerpts === []) {
        continue;
    }
    $source = ['url' => $sourceUrl, 'title' => clip_text($title, 400), 'excerpts' => $excerpts];
    $metadata = $data['sources'][$sourceUrl] ?? [];
    $published = $metadata['age'][3] ?? $metadata['age'][1] ?? null;
    if (is_string($published) && preg_match('~^\d{4}-\d{2}-\d{2}(?:T[\d:.+-]+Z?)?$~D', $published)) {
        $source['publishedAt'] = $published;
    }
    $fetched = $metadata['fetched_content_timestamp'] ?? null;
    if (is_int($fetched) && $fetched > 0 && $fetched < 253402300800) {
        $source['indexedAt'] = gmdate(DATE_ATOM, $fetched);
    }
    $sources[$sourceUrl] = $source;
    if (count($sources) === 4) {
        break;
    }
}

echo json_encode(['sources' => array_values($sources)], JSON_THROW_ON_ERROR | JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE);
