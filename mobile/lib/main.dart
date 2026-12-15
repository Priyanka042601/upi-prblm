import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:muleshield_ai/config/app_theme.dart';
import 'package:muleshield_ai/routing/app_router.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const ProviderScope(child: MuleShieldApp()));
}

class MuleShieldApp extends ConsumerWidget {
  const MuleShieldApp({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final router = ref.watch(appRouterProvider);
    return MaterialApp.router(
      title: 'MuleShield AI',
      debugShowCheckedModeBanner: false,
      theme: AppTheme.darkBlueTheme,
      routerConfig: router,
    );
  }
}
