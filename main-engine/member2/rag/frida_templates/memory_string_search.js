// @id: memory-string-search
// @title: Process Memory String Scanner
// @owasp: MASVS-STORAGE-1
// @tags: storage, memory, ram_scraper, secrets, data_leak
// @desc: Scans readable memory ranges for a target pattern (password, JWT, token) that
//        lingers in RAM after login, seeding the FYP-2 RAM scraper module.
// @applies_to: hardcoded_secrets, sensitive_storage
function scanMemory(pattern) {
  var ranges = Process.enumerateRanges({ protection: 'r--', coalesce: true });
  ranges.forEach(function (range) {
    try {
      Memory.scan(range.base, range.size, pattern, {
        onMatch: function (address) { console.log('[MEM] match at ' + address); },
        onError: function () {},
        onComplete: function () {}
      });
    } catch (e) {}
  });
}
// Example: hex pattern for the ASCII string "password"
scanMemory('70 61 73 73 77 6f 72 64');
