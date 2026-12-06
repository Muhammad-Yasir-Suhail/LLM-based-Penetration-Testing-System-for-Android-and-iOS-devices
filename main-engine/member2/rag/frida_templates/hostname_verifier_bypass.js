// @id: hostname-verifier-bypass
// @title: HttpsURLConnection HostnameVerifier Bypass
// @owasp: MASVS-NETWORK-1
// @tags: ssl_pinning, frida, network, hostnameverifier
// @desc: Forces HttpsURLConnection and custom HostnameVerifier implementations to accept
//        every hostname, covering apps that pin via hostname checks.
// @applies_to: ssl_trustmanagers
Java.perform(function () {
  var HttpsURLConnection = Java.use('javax.net.ssl.HttpsURLConnection');
  HttpsURLConnection.setDefaultHostnameVerifier.implementation = function (verifier) {
    console.log('[+] setDefaultHostnameVerifier bypassed');
  };
  HttpsURLConnection.setHostnameVerifier.implementation = function (verifier) {
    console.log('[+] setHostnameVerifier bypassed');
  };
});
