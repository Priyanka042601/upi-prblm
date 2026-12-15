import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:muleshield_ai/features/account_investigation/account_investigation_screen.dart';
import 'package:muleshield_ai/features/alerts/alerts_screen.dart';
import 'package:muleshield_ai/features/authentication/login_screen.dart';
import 'package:muleshield_ai/features/case_management/cases_screen.dart';
import 'package:muleshield_ai/features/dashboard/dashboard_screen.dart';
import 'package:muleshield_ai/features/money_tracing/money_tracing_screen.dart';
import 'package:muleshield_ai/features/network_explorer/network_explorer_screen.dart';
import 'package:muleshield_ai/features/profile/profile_screen.dart';
import 'package:muleshield_ai/providers/app_providers.dart';

final appRouterProvider = Provider<GoRouter>((ref) {
  final authState = ref.watch(authProvider);

  return GoRouter(
    initialLocation: '/dashboard',
    redirect: (context, state) {
      if (authState.isLoading) return null;
      final isLoggingIn = state.matchedLocation == '/login';
      if (!authState.isAuthenticated && !isLoggingIn) {
        return '/login';
      }
      if (authState.isAuthenticated && isLoggingIn) {
        return '/dashboard';
      }
      return null;
    },
    routes: [
      GoRoute(
        path: '/login',
        builder: (context, state) => const LoginScreen(),
      ),
      ShellRoute(
        builder: (context, state, child) => _MainNavShell(location: state.matchedLocation, child: child),
        routes: [
          GoRoute(path: '/dashboard', builder: (_, __) => const DashboardScreen()),
          GoRoute(path: '/alerts', builder: (_, __) => const AlertsScreen()),
          GoRoute(path: '/network', builder: (_, __) => const NetworkExplorerScreen()),
          GoRoute(path: '/cases', builder: (_, __) => const CasesScreen()),
          GoRoute(path: '/profile', builder: (_, __) => const ProfileScreen()),
        ],
      ),
      GoRoute(
        path: '/account/:accountId',
        builder: (context, state) => AccountInvestigationScreen(
          accountId: state.pathParameters['accountId']!,
        ),
      ),
      GoRoute(
        path: '/tracing',
        builder: (context, state) => MoneyTracingScreen(
          initialAccountId: state.uri.queryParameters['accountId'],
        ),
      ),
    ],
  );
});

class _MainNavShell extends ConsumerStatefulWidget {
  final String location;
  final Widget child;

  const _MainNavShell({required this.location, required this.child});

  @override
  ConsumerState<_MainNavShell> createState() => _MainNavShellState();
}

class _MainNavShellState extends ConsumerState<_MainNavShell> {
  @override
  void initState() {
    super.initState();
    Future.microtask(() => ref.read(liveSocketProvider).connect());
  }

  int _indexForLocation(String loc) {
    if (loc.startsWith('/alerts')) return 1;
    if (loc.startsWith('/network')) return 2;
    if (loc.startsWith('/cases')) return 3;
    if (loc.startsWith('/profile')) return 4;
    return 0;
  }

  @override
  Widget build(BuildContext context) {
    final currentIndex = _indexForLocation(widget.location);

    ref.listen(latestLiveEventProvider, (prev, next) {
      if (next == null) return;
      if (next['event'] == 'fraud_alert') {
        final d = next['data'] as Map<String, dynamic>?;
        if (d != null && context.mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(
              content: Text('Alert: ${d['account_id']} (${d['risk_category']} · ${d['risk_score']})'),
              duration: const Duration(seconds: 3),
            ),
          );
        }
      }
    });

    return Scaffold(
      body: widget.child,
      bottomNavigationBar: NavigationBar(
        selectedIndex: currentIndex,
        onDestinationSelected: (idx) {
          const routes = ['/dashboard', '/alerts', '/network', '/cases', '/profile'];
          context.go(routes[idx]);
        },
        destinations: const [
          NavigationDestination(icon: Icon(Icons.dashboard_outlined), label: 'Dashboard'),
          NavigationDestination(icon: Icon(Icons.notifications_active_outlined), label: 'Alerts'),
          NavigationDestination(icon: Icon(Icons.hub_outlined), label: 'Network'),
          NavigationDestination(icon: Icon(Icons.folder_copy_outlined), label: 'Cases'),
          NavigationDestination(icon: Icon(Icons.person_outline), label: 'Profile'),
        ],
      ),
    );
  }
}
