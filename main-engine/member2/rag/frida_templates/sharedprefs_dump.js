// @id: sharedprefs-dump
// @title: SharedPreferences Read/Write Monitor
// @owasp: MASVS-STORAGE-1
// @tags: insecure_storage, storage, sharedpreferences, credentials
// @desc: Traces SharedPreferences.Editor.putString and getString to capture credentials
//        and tokens written to or read from preferences in cleartext.
// @applies_to: sensitive_storage
Java.perform(function () {
  var Editor = Java.use('android.app.SharedPreferencesImpl$EditorImpl');
  Editor.putString.implementation = function (key, value) {
    console.log('[STORE] SharedPreferences.put ' + key + ' = ' + value);
    return this.putString(key, value);
  };
  var Impl = Java.use('android.app.SharedPreferencesImpl');
  Impl.getString.implementation = function (key, def) {
    var v = this.getString(key, def);
    console.log('[STORE] SharedPreferences.get ' + key + ' = ' + v);
    return v;
  };
});
