// @id: crypto-key-logger
// @title: Cipher Key and Plaintext Logger
// @owasp: MASVS-CRYPTO-1
// @tags: weak_crypto, crypto, cipher, secretkeyspec, key_logging
// @desc: Captures SecretKeySpec key material and Cipher.doFinal inputs/outputs, exposing
//        hardcoded keys and weak modes such as AES/ECB or DES.
// @applies_to: crypto_misuse, hardcoded_secrets
Java.perform(function () {
  var SecretKeySpec = Java.use('javax.crypto.spec.SecretKeySpec');
  SecretKeySpec.$init.overload('[B', 'java.lang.String').implementation = function (keyBytes, algo) {
    console.log('[CRYPTO] SecretKeySpec algo=' + algo + ' key(hex)=' + bytesToHex(keyBytes));
    return this.$init(keyBytes, algo);
  };
  var Cipher = Java.use('javax.crypto.Cipher');
  Cipher.doFinal.overload('[B').implementation = function (input) {
    var out = this.doFinal(input);
    console.log('[CRYPTO] ' + this.getAlgorithm() + ' doFinal in=' + bytesToHex(input) + ' out=' + bytesToHex(out));
    return out;
  };
  function bytesToHex(bytes) {
    var hex = '';
    for (var i = 0; i < bytes.length; i++) {
      var b = (bytes[i] & 0xff).toString(16);
      hex += b.length === 1 ? '0' + b : b;
    }
    return hex;
  }
});
