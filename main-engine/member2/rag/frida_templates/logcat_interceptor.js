// @id: logcat-interceptor
// @title: Log Output Interceptor
// @owasp: MASVS-STORAGE-2
// @tags: storage, logging, data_leak, logcat
// @desc: Hooks android.util.Log to surface sensitive values the app writes to logcat,
//        a classic insecure-logging leak in InsecureBankv2 and AndroGoat.
// @applies_to: sensitive_storage
Java.perform(function () {
  var Log = Java.use('android.util.Log');
  ['d', 'v', 'i', 'w', 'e'].forEach(function (level) {
    Log[level].overload('java.lang.String', 'java.lang.String').implementation = function (tag, msg) {
      console.log('[LOG:' + level + '] ' + tag + ': ' + msg);
      return this[level](tag, msg);
    };
  });
});
