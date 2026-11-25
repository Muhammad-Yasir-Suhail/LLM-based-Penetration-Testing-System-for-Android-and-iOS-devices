// @id: root-detection-paths
// @title: Root Detection Bypass (su binary and path checks)
// @owasp: MASVS-RESILIENCE-1
// @tags: root_detection, frida, resilience, su, superuser
// @desc: Hooks File.exists and Runtime.exec to hide common su binaries and Superuser.apk,
//        defeating path-based root checks such as InsecureBankv2's doesSuperuserApkExist.
// @applies_to: root_detection
Java.perform(function () {
  var suspicious = ['su', 'superuser.apk', 'magisk', 'busybox', '/system/xbin/su', '/system/app/Superuser.apk'];
  var File = Java.use('java.io.File');
  File.exists.implementation = function () {
    var path = this.getAbsolutePath().toLowerCase();
    for (var i = 0; i < suspicious.length; i++) {
      if (path.indexOf(suspicious[i]) !== -1) {
        console.log('[+] Hiding root artefact: ' + path);
        return false;
      }
    }
    return this.exists();
  };

  var Runtime = Java.use('java.lang.Runtime');
  Runtime.exec.overload('java.lang.String').implementation = function (cmd) {
    if (cmd.indexOf('su') !== -1 || cmd.indexOf('which') !== -1) {
      console.log('[+] Blocking root-check exec: ' + cmd);
      cmd = 'echo';
    }
    return this.exec(cmd);
  };
});
