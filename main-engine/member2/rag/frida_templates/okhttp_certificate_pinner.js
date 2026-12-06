// @id: okhttp-cert-pinner
// @title: OkHttp3 CertificatePinner Bypass
// @owasp: MASVS-NETWORK-1
// @tags: ssl_pinning, frida, network, okhttp, certificatepinner
// @desc: Neutralises okhttp3.CertificatePinner.check so pinned OkHttp clients accept the
//        proxy certificate. Pair with the universal bypass for apps using both.
// @applies_to: ssl_trustmanagers
Java.perform(function () {
  try {
    var CertificatePinner = Java.use('okhttp3.CertificatePinner');
    CertificatePinner.check.overload('java.lang.String', 'java.util.List').implementation = function (host, peerCerts) {
      console.log('[+] OkHttp CertificatePinner.check bypassed for ' + host);
      return;
    };
  } catch (e) {
    console.log('[-] okhttp3.CertificatePinner not present: ' + e);
  }
});
