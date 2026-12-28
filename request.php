<?php
/**
 * Backup Scheduler - licence request endpoint.
 *
 * Receives the public licence request form (POST, same-origin), validates it,
 * e-mails the details to sales@ and support@, and stores a protected copy on
 * the server so a request is never lost if mail delivery is delayed.
 *
 * GET request.php?ping=1  -> small health check used after deployment.
 */

declare(strict_types=1);

header('Content-Type: application/json; charset=utf-8');
header('X-Content-Type-Options: nosniff');
header('Cache-Control: no-store, max-age=0');
header('Referrer-Policy: same-origin');

const BS_SALES_TO    = 'sales@backupscheduler.in';
const BS_SUPPORT_TO  = 'support@backupscheduler.in';
const BS_FROM_ADDR   = 'no-reply@backupscheduler.in';
const BS_FROM_NAME   = 'Backup Scheduler Website';
const BS_RATE_WINDOW = 900;   // 15 minutes per IP
const BS_RATE_MAX    = 5;
const BS_GLOBAL_WINDOW = 3600;
const BS_GLOBAL_MAX  = 60;
const BS_MAX_BODY    = 65536; // bytes

/**
 * Send a JSON response and stop.
 */
function bs_respond(int $code, array $payload): void
{
    http_response_code($code);
    echo json_encode($payload, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
    exit;
}

function bs_fail(int $code, string $message, array $extra = []): void
{
    bs_respond($code, ['ok' => false, 'message' => $message] + $extra);
}

/**
 * Trim, drop control characters and limit length.
 */
function bs_clean(string $value, int $max): string
{
    $value = trim($value);
    $value = preg_replace('/[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]+/u', '', $value) ?? '';
    if (function_exists('mb_substr')) {
        return mb_substr($value, 0, $max, 'UTF-8');
    }
    return substr($value, 0, $max);
}

function bs_header_safe(string $value): string
{
    return trim(preg_replace('/[\r\n]+/', ' ', $value) ?? '');
}

/**
 * Private directory for rate-limit counters and a copy of each request.
 * Prefers a folder outside the web root; falls back to a denied dot-folder.
 */
function bs_private_dir(): string
{
    static $dir = null;
    if ($dir !== null) {
        return $dir;
    }

    $candidates = [
        dirname(__DIR__) . '/bs-private',
        __DIR__ . '/.bs-private',
    ];

    foreach ($candidates as $candidate) {
        if (!is_dir($candidate)) {
            @mkdir($candidate, 0700, true);
        }
        if (!is_dir($candidate) || !is_writable($candidate)) {
            continue;
        }
        // Only the fallback lives under the web root, so deny direct access.
        if ($candidate === __DIR__ . '/.bs-private') {
            $htaccess = $candidate . '/.htaccess';
            if (!file_exists($htaccess)) {
                @file_put_contents(
                    $htaccess,
                    "<IfModule mod_authz_core.c>\n  Require all denied\n</IfModule>\n"
                    . "<IfModule !mod_authz_core.c>\n  Deny from all\n</IfModule>\n"
                );
            }
            if (!file_exists($candidate . '/index.html')) {
                @file_put_contents($candidate . '/index.html', '');
            }
        }
        return $dir = $candidate;
    }

    $dir = rtrim(sys_get_temp_dir(), '/\\') . '/bs-private-' . substr(hash('sha256', __DIR__), 0, 12);
    if (!is_dir($dir)) {
        @mkdir($dir, 0700, true);
    }
    return $dir;
}

/**
 * Sliding-window limiter. Returns [allowed, retryAfterSeconds].
 */
function bs_rate_check(string $key, int $max, int $window, string $folder): array
{
    $dir = bs_private_dir() . '/rate';
    if (!is_dir($dir)) {
        @mkdir($dir, 0700, true);
    }
    $file = $dir . '/' . $folder . '-' . hash('sha256', $key) . '.json';
    $now = time();
    $fh = @fopen($file, 'c+');
    if (!$fh) {
        return [true, 0]; // never block requests because of a filesystem hiccup
    }

    flock($fh, LOCK_EX);
    $raw = stream_get_contents($fh);
    $hits = json_decode($raw ?: '[]', true);
    if (!is_array($hits)) {
        $hits = [];
    }
    $hits = array_values(array_filter(
        $hits,
        static fn ($t): bool => is_int($t) && $t > $now - $window
    ));

    $allowed = count($hits) < $max;
    $retry = 0;
    if ($allowed) {
        $hits[] = $now;
    } else {
        $retry = max(1, (int) min($hits) + $window - $now);
    }

    rewind($fh);
    ftruncate($fh, 0);
    fwrite($fh, json_encode($hits));
    fflush($fh);
    flock($fh, LOCK_UN);
    fclose($fh);

    return [$allowed, $retry];
}

/**
 * Best-effort cleanup of stale rate-limit files.
 */
function bs_rate_prune(): void
{
    $dir = bs_private_dir() . '/rate';
    if (!is_dir($dir)) {
        return;
    }
    $cutoff = time() - 86400;
    foreach ((array) @glob($dir . '/*.json') as $file) {
        if (is_string($file) && @filemtime($file) < $cutoff) {
            @unlink($file);
        }
    }
}

function bs_mime_header(string $text): string
{
    if (function_exists('mb_encode_mimeheader')) {
        return mb_encode_mimeheader($text, 'UTF-8', 'B');
    }
    return preg_replace('/[^\x20-\x7E]/', '?', $text) ?? $text;
}

function bs_mail_enabled(): bool
{
    if (!function_exists('mail')) {
        return false;
    }
    $disabled = (string) ini_get('disable_functions');
    if ($disabled !== '') {
        $list = array_map('trim', explode(',', strtolower($disabled)));
        if (in_array('mail', $list, true)) {
            return false;
        }
    }
    return true;
}

/**
 * Send one plain-text message. Returns true when the MTA accepted it.
 */
function bs_send_mail(string $to, string $subject, string $body, string $replyTo): bool
{
    if (!bs_mail_enabled()) {
        return false;
    }

    $encodedSubject = bs_mime_header($subject);
    $headers = [
        'MIME-Version: 1.0',
        'Content-Type: text/plain; charset=UTF-8',
        'Content-Transfer-Encoding: 8bit',
        'From: ' . bs_mime_header(BS_FROM_NAME) . ' <' . BS_FROM_ADDR . '>',
        'Reply-To: ' . $replyTo,
        'X-Mailer: BackupScheduler-Web/1.0',
    ];

    $params = (PHP_OS_FAMILY === 'Windows') ? '' : '-f' . BS_FROM_ADDR;

    // The local part of the body is 8bit; mail() accepts raw UTF-8 here.
    return @mail($to, $encodedSubject, $body, implode("\r\n", $headers), $params);
}

/* -------------------------------------------------------------------------
 * Request routing
 * ---------------------------------------------------------------------- */

$method = strtoupper((string) ($_SERVER['REQUEST_METHOD'] ?? 'GET'));

if ($method === 'GET') {
    if (isset($_GET['ping'])) {
        bs_respond(200, [
            'ok' => true,
            'service' => 'backup-scheduler-licence-request',
            'version' => 1,
            'mail' => bs_mail_enabled(),
            'time' => gmdate('c'),
        ]);
    }
    header('Allow: POST');
    bs_fail(405, 'Use the licence request form to send a request.');
}

if ($method !== 'POST') {
    header('Allow: POST');
    bs_fail(405, 'Use POST to submit a licence request.');
}

// Same-origin guard. Browsers send Origin on cross-origin POSTs; curl/scripts
// that omit it still have to pass validation and rate limiting.
$fetchSite = strtolower((string) ($_SERVER['HTTP_SEC_FETCH_SITE'] ?? ''));
if ($fetchSite !== '' && !in_array($fetchSite, ['same-origin', 'same-site', 'none'], true)) {
    bs_fail(403, 'Cross-site requests are not accepted.');
}
$origin = (string) ($_SERVER['HTTP_ORIGIN'] ?? '');
$hostHeader = strtolower((string) ($_SERVER['HTTP_HOST'] ?? ''));
$hostOnly = preg_replace('/:\d+$/', '', $hostHeader) ?? $hostHeader;
if ($origin !== '') {
    $originHost = strtolower((string) parse_url($origin, PHP_URL_HOST));
    $originScheme = strtolower((string) parse_url($origin, PHP_URL_SCHEME));
    $known = ['backupscheduler.in', 'www.backupscheduler.in'];
    if (!in_array($originHost, $known, true) && $originHost !== $hostOnly) {
        bs_fail(403, 'Cross-origin requests are not accepted.');
    }
    if ($originScheme !== 'https' && !in_array($originHost, ['localhost', '127.0.0.1'], true)) {
        bs_fail(403, 'Please use the secure https://backupscheduler.in form.');
    }
}

$declaredLength = (int) ($_SERVER['CONTENT_LENGTH'] ?? 0);
if ($declaredLength > BS_MAX_BODY) {
    bs_fail(413, 'The request is too large.');
}

$contentType = strtolower((string) ($_SERVER['CONTENT_TYPE'] ?? ''));
$rawBody = file_get_contents('php://input');
if ($rawBody === false || strlen($rawBody) > BS_MAX_BODY) {
    bs_fail(413, 'The request is too large.');
}

if (str_contains($contentType, 'application/json')) {
    $decoded = json_decode($rawBody, true);
    if (!is_array($decoded)) {
        bs_fail(400, 'The request could not be read. Please try again.');
    }
    $input = $decoded;
} else {
    if ($rawBody !== '' && empty($_POST)) {
        parse_str($rawBody, $parsed);
        $input = is_array($parsed) ? $parsed : [];
    } else {
        $input = $_POST;
    }
}

$field = static function (string $name) use ($input): string {
    $value = $input[$name] ?? '';
    return is_scalar($value) ? (string) $value : '';
};

// Honeypot and timing trap. Real visitors never see the "website" field and
// take more than a moment to fill in the form. Bots get a harmless "ok" so
// they do not learn how the filter works.
$honeypot = trim($field('website'));
$started = (int) $field('form_started');
$nowMs = (int) floor(microtime(true) * 1000);
$tooFast = ($started > 0) && (($nowMs - $started) < 1200 || ($nowMs - $started) > 12 * 3600 * 1000);
if ($honeypot !== '' || $tooFast) {
    bs_respond(200, [
        'ok' => true,
        'message' => 'Thank you - your licence request has been received.',
    ]);
}

/* -------------------------------------------------------------------------
 * Validation
 * ---------------------------------------------------------------------- */

$errors = [];

$machineId = strtoupper(preg_replace('/\s+/', '', $field('machine_id')) ?? '');
if (!preg_match('/^[0-9A-F]{4}(-?[0-9A-F]{4}){3}$/', $machineId)) {
    $errors['machine_id'] = 'Enter the 16-character Machine ID shown in Settings > License.';
} else {
    $hex = str_replace('-', '', $machineId);
    $machineId = implode('-', str_split($hex, 4));
}

$editionRaw = strtolower(trim($field('edition')));
if (str_starts_with($editionRaw, 'standard')) {
    $edition = 'Standard';
} elseif (str_starts_with($editionRaw, 'enterprise pro') || $editionRaw === 'enterprise_pro' || $editionRaw === 'enterprisepro') {
    $edition = 'Enterprise Pro';
} elseif (str_starts_with($editionRaw, 'enterprise')) {
    $edition = 'Enterprise';
} else {
    $edition = '';
    $errors['edition'] = 'Choose Standard, Enterprise or Enterprise Pro.';
}

$termMap = [
    '30' => '1 month',
    '90' => '3 months',
    '180' => '6 months',
    '365' => '1 year',
    '730' => '2 years',
    '1095' => '3 years',
];
$termRaw = strtolower(trim($field('term')));
$term = $termMap[$termRaw] ?? '';
if ($term === '') {
    foreach ($termMap as $label) {
        if (str_starts_with($termRaw, strtolower($label))) {
            $term = $label;
            break;
        }
    }
}
if ($term === '') {
    $errors['term'] = 'Choose a licence term of 1 month or longer.';
}

$fullName = bs_clean(preg_replace('/\s+/u', ' ', $field('contact_name')) ?? '', 80);
if (function_exists('mb_strlen') ? mb_strlen($fullName, 'UTF-8') < 2 : strlen($fullName) < 2) {
    $errors['contact_name'] = 'Enter your name so our team knows who to contact.';
}

$phone = bs_clean($field('phone'), 25);
$digits = preg_replace('/\D+/', '', $phone) ?? '';
if (!preg_match('/^[0-9+()\-.\s]+$/', $phone) || strlen($digits) < 7 || strlen($digits) > 15) {
    $errors['phone'] = 'Enter a valid phone number with 7 to 15 digits.';
}

$email = bs_clean($field('email'), 254);
if ($email === '' || !filter_var($email, FILTER_VALIDATE_EMAIL)) {
    $errors['email'] = 'Enter a valid e-mail address.';
}

$notes = bs_clean($field('notes'), 2000);
$notes = str_replace(["\r\n", "\r"], "\n", $notes);

if ($errors) {
    bs_fail(422, 'Please check the highlighted details and try again.', ['errors' => $errors]);
}

/* -------------------------------------------------------------------------
 * Rate limiting
 * ---------------------------------------------------------------------- */

$ip = (string) ($_SERVER['REMOTE_ADDR'] ?? 'unknown');
[$ipAllowed, $retryAfter] = bs_rate_check($ip, BS_RATE_MAX, BS_RATE_WINDOW, 'ip');
[$globalAllowed, $globalRetry] = bs_rate_check('global', BS_GLOBAL_MAX, BS_GLOBAL_WINDOW, 'all');

if (!$ipAllowed || !$globalAllowed) {
    $wait = max($retryAfter, $globalRetry, 60);
    $mins = max(1, (int) ceil($wait / 60));
    header('Retry-After: ' . $wait);
    bs_fail(429, "Too many licence requests were sent from this connection. Please try again in {$mins} minute" . ($mins === 1 ? '' : 's') . ', or e-mail sales@backupscheduler.in directly.');
}

if (random_int(1, 25) === 1) {
    bs_rate_prune();
}

/* -------------------------------------------------------------------------
 * Compose and deliver
 * ---------------------------------------------------------------------- */

$submittedAt = gmdate('Y-m-d H:i:s') . ' UTC';
$ipHash = substr(hash('sha256', $ip . '|' . __DIR__), 0, 16);
$reference = strtoupper(bin2hex(random_bytes(4)));
$userAgent = bs_clean((string) ($_SERVER['HTTP_USER_AGENT'] ?? ''), 200);

$subject = "[Licence request {$reference}] {$edition} - {$term} - {$fullName}";

$lines = [
    'New Backup Scheduler licence request',
    '====================================',
    '',
    'Reference:   ' . $reference,
    'Machine ID:  ' . $machineId,
    'Edition:     ' . $edition,
    'Term:        ' . $term,
    'Name:        ' . $fullName,
    'Phone:       ' . $phone,
    'E-mail:      ' . $email,
    '',
    'Notes:',
    ($notes !== '' ? $notes : '(none)'),
    '',
    '------------------------------------',
    'Received: ' . $submittedAt,
    'Source:   https://backupscheduler.in/licensing.html#request',
    '',
    'Reply directly to this e-mail to answer the customer.',
    'The customer asked for a signed licence key for the Machine ID above.',
];

$body = implode("\r\n", $lines);

$replyTo = bs_header_safe($email);
$sentSales = bs_send_mail(BS_SALES_TO, $subject, $body, $replyTo);
$sentSupport = bs_send_mail(BS_SUPPORT_TO, $subject, $body, $replyTo);
$delivered = $sentSales || $sentSupport;

// Always keep a protected copy so a request can be recovered even when the
// mail queue is slow or one mailbox rejects the message.
$saved = false;
$requestsDir = bs_private_dir() . '/requests';
if (!is_dir($requestsDir)) {
    @mkdir($requestsDir, 0700, true);
}
$record = [
    'reference' => $reference,
    'received_utc' => $submittedAt,
    'machine_id' => $machineId,
    'edition' => $edition,
    'term' => $term,
    'contact_name' => $fullName,
    'phone' => $phone,
    'email' => $email,
    'notes' => $notes,
    'ip_hash' => $ipHash,
    'user_agent' => $userAgent,
    'mail_sales' => $sentSales,
    'mail_support' => $sentSupport,
];
$recordFile = $requestsDir . '/' . gmdate('Ymd-His') . '-' . strtolower($reference) . '.json';
$encodedRecord = json_encode($record, JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
if ($encodedRecord !== false && @file_put_contents($recordFile, $encodedRecord, LOCK_EX) !== false) {
    @chmod($recordFile, 0600);
    $saved = true;
}

if (!$delivered) {
    $fallbackSubject = 'Backup Scheduler licence request - ' . $edition;
    $fallbackBody = implode("\r\n", [
        'Machine ID: ' . $machineId,
        'Edition: ' . $edition,
        'Term: ' . $term,
        'Name: ' . $fullName,
        'Phone: ' . $phone,
        'Contact e-mail: ' . $email,
        '',
        ($notes !== '' ? "Notes:\n" . $notes . "\n" : ''),
        'Please contact me about a signed licence key for this machine.',
    ]);
    $fallback = 'mailto:' . BS_SALES_TO . ',' . BS_SUPPORT_TO
        . '?subject=' . rawurlencode($fallbackSubject)
        . '&body=' . rawurlencode($fallbackBody);

    bs_fail(502, $saved
        ? 'We could not deliver your request automatically just now, but it has been saved for our team. You can also send it with one click using your e-mail app.'
        : 'We could not deliver your request automatically just now. Please send it using your e-mail app or write to sales@backupscheduler.in.', [
            'reference' => $reference,
            'fallback' => $fallback,
            'saved' => $saved,
        ]);
}

bs_respond(200, [
    'ok' => true,
    'reference' => $reference,
    'message' => "Thank you - your licence request ({$reference}) has been sent to our sales and support team. We will reply by e-mail or phone within one business day.",
    'delivered' => ['sales' => $sentSales, 'support' => $sentSupport],
]);
