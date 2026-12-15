import 'package:flutter_secure_storage/flutter_secure_storage.dart';

class TokenStorage {
  static const _tokenKey = 'muleshield_jwt_token';
  static const _userEmailKey = 'muleshield_user_email';

  final FlutterSecureStorage _storage = const FlutterSecureStorage(
    aOptions: AndroidOptions(encryptedSharedPreferences: true),
  );

  Future<void> saveToken(String token, String email) async {
    await _storage.write(key: _tokenKey, value: token);
    await _storage.write(key: _userEmailKey, value: email);
  }

  Future<String?> readToken() async {
    return _storage.read(key: _tokenKey);
  }

  Future<String?> readEmail() async {
    return _storage.read(key: _userEmailKey);
  }

  Future<void> clear() async {
    await _storage.delete(key: _tokenKey);
    await _storage.delete(key: _userEmailKey);
  }
}
