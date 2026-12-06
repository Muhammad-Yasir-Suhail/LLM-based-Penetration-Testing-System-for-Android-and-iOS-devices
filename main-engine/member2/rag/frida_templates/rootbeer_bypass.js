// @id: rootbeer-bypass
// @title: RootBeer Library Bypass
// @owasp: MASVS-RESILIENCE-1
// @tags: root_detection, frida, resilience, rootbeer
// @desc: Forces every RootBeer detection method to report an unrooted device, covering
//        apps that use the popular com.scottyab.rootbeer library.
// @applies_to: root_detection
Java.perform(function () {
  try {
    var RootBeer = Java.use('com.scottyab.rootbeer.RootBeer');
    var methods = ['isRooted', 'isRootedWithoutBusyBoxCheck', 'checkForSuBinary',
      'checkForBusyBoxBinary', 'detectRootManagementApps', 'checkForDangerousProps'];
    methods.forEach(function (m) {
      try {
        RootBeer[m].implementation = function () {
          console.log('[+] RootBeer.' + m + ' -> false');
          return false;
        };
      } catch (e) {}
    });
  } catch (e) {
    console.log('[-] RootBeer not present: ' + e);
  }
});
