import 'dart:async';
import 'dart:convert';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:muleshield_ai/config/app_config.dart';
import 'package:muleshield_ai/services/api_client.dart';
import 'package:muleshield_ai/services/token_storage.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

final tokenStorageProvider = Provider<TokenStorage>((ref) => TokenStorage());

final apiClientProvider = Provider<ApiClient>((ref) {
  return ApiClient(tokenStorage: ref.watch(tokenStorageProvider));
});

class AuthState {
  final bool isAuthenticated;
  final bool isLoading;
  final Map<String, dynamic>? user;
  final String? error;

  const AuthState({
    this.isAuthenticated = false,
    this.isLoading = true,
    this.user,
    this.error,
  });

  String get role => (user?['role'] as String?) ?? 'investigator';
  bool get isAdmin => role == 'admin';
  String get fullName => (user?['full_name'] as String?) ?? 'Investigator';
  String get email => (user?['email'] as String?) ?? '';
  bool get notificationsEnabled => (user?['notifications_enabled'] as bool?) ?? true;

  AuthState copyWith({
    bool? isAuthenticated,
    bool? isLoading,
    Map<String, dynamic>? user,
    String? error,
  }) {
    return AuthState(
      isAuthenticated: isAuthenticated ?? this.isAuthenticated,
      isLoading: isLoading ?? this.isLoading,
      user: user ?? this.user,
      error: error,
    );
  }
}

class AuthNotifier extends StateNotifier<AuthState> {
  final ApiClient _api;
  final TokenStorage _storage;

  AuthNotifier(this._api, this._storage) : super(const AuthState()) {
    restoreSession();
  }

  Future<void> restoreSession() async {
    final token = await _storage.readToken();
    if (token == null || token.isEmpty) {
      state = const AuthState(isAuthenticated: false, isLoading: false);
      return;
    }
    try {
      final user = await _api.getMe();
      state = AuthState(isAuthenticated: true, isLoading: false, user: user);
    } catch (_) {
      await _storage.clear();
      state = const AuthState(isAuthenticated: false, isLoading: false);
    }
  }

  Future<bool> login(String email, String password) async {
    state = state.copyWith(isLoading: true, error: null);
    try {
      final res = await _api.login(email.trim(), password);
      final token = res['access_token'] as String;
      final user = res['user'] as Map<String, dynamic>;
      await _storage.saveToken(token, user['email'] as String);
      state = AuthState(isAuthenticated: true, isLoading: false, user: user);
      return true;
    } catch (e) {
      state = AuthState(isAuthenticated: false, isLoading: false, error: e.toString());
      return false;
    }
  }

  Future<void> toggleNotifications(bool enabled) async {
    try {
      final updated = await _api.updatePreferences(notificationsEnabled: enabled);
      state = state.copyWith(user: updated);
    } catch (_) {}
  }

  Future<void> logout() async {
    await _storage.clear();
    state = const AuthState(isAuthenticated: false, isLoading: false, user: null);
  }
}

final authProvider = StateNotifierProvider<AuthNotifier, AuthState>((ref) {
  return AuthNotifier(ref.watch(apiClientProvider), ref.watch(tokenStorageProvider));
});

// Shared UI refresh signal triggered by WebSocket live ticks or manual refresh
final liveRefreshTickProvider = StateProvider<int>((ref) => 0);
final latestLiveEventProvider = StateProvider<Map<String, dynamic>?>((ref) => null);

class LiveSocketController {
  final Ref _ref;
  WebSocketChannel? _channel;
  StreamSubscription? _sub;

  LiveSocketController(this._ref);

  Future<void> connect() async {
    if (_channel != null) return;
    try {
      final channel = WebSocketChannel.connect(Uri.parse(AppConfig.wsUrl));
      _channel = channel;
      await channel.ready;
      _sub = channel.stream.listen(
        (raw) {
          try {
            final msg = jsonDecode(raw.toString()) as Map<String, dynamic>;
            final event = msg['event'] as String?;
            if (event == 'simulation_tick' ||
                event == 'fraud_alert' ||
                event == 'analysis_completed' ||
                event == 'dataset_simulated') {
              _ref.read(latestLiveEventProvider.notifier).state = msg;
              _ref.read(liveRefreshTickProvider.notifier).state++;
            }
          } catch (_) {}
        },
        onError: (_) => disconnect(),
        onDone: () => disconnect(),
        cancelOnError: true,
      );
    } catch (_) {
      disconnect();
    }
  }

  void disconnect() {
    _sub?.cancel();
    _sub = null;
    _channel?.sink.close();
    _channel = null;
  }
}

final liveSocketProvider = Provider<LiveSocketController>((ref) {
  final ctrl = LiveSocketController(ref);
  ref.onDispose(ctrl.disconnect);
  return ctrl;
});

// Data Providers
final dashboardSummaryProvider = FutureProvider.autoDispose<Map<String, dynamic>>((ref) async {
  ref.watch(liveRefreshTickProvider);
  return ref.watch(apiClientProvider).getDashboardSummary();
});

final fraudTrendsProvider = FutureProvider.autoDispose<Map<String, dynamic>>((ref) async {
  ref.watch(liveRefreshTickProvider);
  return ref.watch(apiClientProvider).getFraudTrends();
});

final modelMetricsProvider = FutureProvider.autoDispose<Map<String, dynamic>>((ref) async {
  return ref.watch(apiClientProvider).getModelMetrics();
});

final investigatorsProvider = FutureProvider.autoDispose<List<Map<String, dynamic>>>((ref) async {
  final res = await ref.watch(apiClientProvider).getInvestigators();
  return List<Map<String, dynamic>>.from(res['items'] as List);
});

final notificationsProvider = FutureProvider.autoDispose<Map<String, dynamic>>((ref) async {
  ref.watch(liveRefreshTickProvider);
  return ref.watch(apiClientProvider).getNotifications();
});
