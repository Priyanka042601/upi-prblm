import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:muleshield_ai/config/app_theme.dart';
import 'package:muleshield_ai/features/authentication/login_screen.dart';
import 'package:muleshield_ai/features/dashboard/dashboard_screen.dart';
import 'package:muleshield_ai/main.dart';
import 'package:muleshield_ai/providers/app_providers.dart';
import 'package:muleshield_ai/services/api_client.dart';
import 'package:muleshield_ai/services/token_storage.dart';
import 'package:muleshield_ai/shared/widgets.dart';

class _MemoryTokenStorage extends TokenStorage {
  String? _token;
  String? _email;

  @override
  Future<void> saveToken(String token, String email) async {
    _token = token;
    _email = email;
  }

  @override
  Future<String?> readToken() async => _token;

  @override
  Future<String?> readEmail() async => _email;

  @override
  Future<void> clear() async {
    _token = null;
    _email = null;
  }
}

class _FakeApiClient extends ApiClient {
  final bool failDashboard;
  _FakeApiClient({this.failDashboard = false}) : super(tokenStorage: _MemoryTokenStorage());

  @override
  Future<Map<String, dynamic>> login(String email, String password) async {
    return {
      'access_token': 'fake.jwt.token',
      'token_type': 'bearer',
      'user': {
        'id': 1,
        'email': email,
        'full_name': 'Ananya Rao',
        'role': 'investigator',
        'is_active': true,
        'notifications_enabled': true,
        'created_at': '2026-11-01T00:00:00Z',
      },
    };
  }

  @override
  Future<Map<String, dynamic>> getDashboardSummary() async {
    if (failDashboard) throw ApiException('Simulated backend failure');
    return {
      'kpis': {
        'total_accounts_monitored': 280,
        'transactions_analysed': 2400,
        'suspicious_accounts_detected': 28,
        'active_mule_networks': 4,
        'open_investigations': 2,
        'high_risk_alerts': 12,
      },
      'risk_distribution': {'Low': 230, 'Medium': 22, 'High': 18, 'Critical': 10},
      'recent_alerts': [
        {
          'id': 1,
          'alert_code': 'ALT-1001',
          'account_id': 'ACC-1255',
          'risk_score': 92,
          'risk_category': 'Critical',
          'connected_suspicious_count': 3,
          'explanation_summary': 'Short forwarding delay and 3 suspicious neighbors',
          'status': 'open',
          'detected_at': '2026-11-15T10:00:00Z',
        },
      ],
      'recent_investigations': [],
    };
  }

  @override
  Future<Map<String, dynamic>> getFraudTrends() async => {'series': []};

  @override
  Future<Map<String, dynamic>> getModelMetrics() async => {'models': {}};

  @override
  Future<Map<String, dynamic>> getAlerts({
    String? riskCategory,
    String? status,
    String sortBy = 'date_desc',
  }) async {
    return {
      'total': 1,
      'items': [
        {
          'id': 1,
          'alert_code': 'ALT-1001',
          'account_id': 'ACC-1255',
          'risk_score': 92,
          'risk_category': 'Critical',
          'connected_suspicious_count': 3,
          'explanation_summary': 'Short forwarding delay and 3 suspicious neighbors',
          'evidence_items': [],
          'status': 'open',
          'assigned_to_user_id': null,
          'assigned_to_name': null,
          'detected_at': '2026-11-15T10:00:00Z',
          'reviewed_at': null,
        },
      ],
    };
  }

  @override
  Future<Map<String, dynamic>> getSimulationStatus() async => {'running': false};
}

void main() {
  testWidgets('Login screen renders blue/black theme, authenticates, and navigates', (tester) async {
    final storage = _MemoryTokenStorage();
    final fakeApi = _FakeApiClient();

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          tokenStorageProvider.overrideWithValue(storage),
          apiClientProvider.overrideWithValue(fakeApi),
        ],
        child: const MuleShieldApp(),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.byType(LoginScreen), findsOneWidget);
    expect(find.text('Smurfer'), findsOneWidget);
    expect(find.text('Sign In'), findsOneWidget);

    await tester.tap(find.text('Sign In'));
    await tester.pumpAndSettle();

    // After login, router navigates to DashboardScreen
    expect(find.byType(DashboardScreen), findsOneWidget);
    expect(find.text('280'), findsOneWidget);

    await tester.scrollUntilVisible(
      find.text('ACC-1255'),
      300,
      scrollable: find.byType(Scrollable).first,
    );
    expect(find.text('ACC-1255'), findsOneWidget);

    // Navigate to Alerts tab
    await tester.tap(find.text('Alerts'));
    await tester.pumpAndSettle();
    expect(find.text('Risk Alerts'), findsOneWidget);
    expect(find.text('Mark Reviewed'), findsOneWidget);
  });

  testWidgets('Dashboard renders error state with retry when API fails', (tester) async {
    final storage = _MemoryTokenStorage();
    await storage.saveToken('token', 'investigator@muleshield.in');
    final fakeApi = _FakeApiClient(failDashboard: true);

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          tokenStorageProvider.overrideWithValue(storage),
          apiClientProvider.overrideWithValue(fakeApi),
        ],
        child: MaterialApp(
          theme: AppTheme.monochromeTheme,
          home: const DashboardScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.byType(AsyncErrorView), findsOneWidget);
    expect(find.text('Simulated backend failure'), findsOneWidget);
    expect(find.text('Retry'), findsOneWidget);
  });

  testWidgets('RiskBadge displays category and score', (tester) async {
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.monochromeTheme,
        home: const Scaffold(
          body: Center(child: RiskBadge(category: 'Critical', score: 94)),
        ),
      ),
    );

    expect(find.text('Critical · 94'), findsOneWidget);
  });
}
