// @id: sqlite-query-hook
// @title: SQLite Query and Insert Monitor
// @owasp: MASVS-STORAGE-1
// @tags: insecure_storage, storage, sqlite, database
// @desc: Hooks SQLiteDatabase execSQL and rawQuery to reveal unencrypted local databases
//        and any query built from untrusted input (local SQLi).
// @applies_to: sensitive_storage
Java.perform(function () {
  var SQLiteDatabase = Java.use('android.database.sqlite.SQLiteDatabase');
  SQLiteDatabase.execSQL.overload('java.lang.String').implementation = function (sql) {
    console.log('[DB] execSQL: ' + sql);
    return this.execSQL(sql);
  };
  SQLiteDatabase.rawQuery.overload('java.lang.String', '[Ljava.lang.String;').implementation = function (sql, args) {
    console.log('[DB] rawQuery: ' + sql);
    return this.rawQuery(sql, args);
  };
});
