import 'package:flutter/foundation.dart';

class AppConfig {
  // Android emulator maps 10.0.2.2 to host localhost; override via --dart-define=API_BASE_URL=...
  static const String _envBaseUrl = String.fromEnvironment('API_BASE_URL', defaultValue: '');

  static String get baseUrl {
    if (_envBaseUrl.isNotEmpty) return _envBaseUrl;
    if (kIsWeb) return 'http://127.0.0.1:8000';
    if (defaultTargetPlatform == TargetPlatform.android) {
      return 'http://10.0.2.2:8000';
    }
    return 'http://127.0.0.1:8000';
  }

  static String get wsUrl {
    final httpBase = baseUrl;
    if (httpBase.startsWith('https://')) {
      return '${httpBase.replaceFirst('https://', 'wss://')}/ws/live';
    }
    return '${httpBase.replaceFirst('http://', 'ws://')}/ws/live';
  }
}
