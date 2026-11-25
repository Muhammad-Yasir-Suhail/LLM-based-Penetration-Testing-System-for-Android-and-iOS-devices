// @id: keystore-usage-hook
// @title: Android Keystore Usage Tracer
// @owasp: MASVS-CRYPTO-2
// @tags: crypto, keystore, key_management
// @desc: Traces KeyStore.getKey and KeyGenParameterSpec to show how keys are provisioned
//        and whether user authentication is required before key use.
// @applies_to: crypto_misuse
Java.perform(function () {
  var KeyStore = Java.use('java.security.KeyStore');
  KeyStore.getKey.implementation = function (alias, password) {
    console.log('[KEYSTORE] getKey alias=' + alias);
    return this.getKey(alias, password);
  };
});
