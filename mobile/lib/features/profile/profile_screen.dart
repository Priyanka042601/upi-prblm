import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:muleshield_ai/config/app_config.dart';
import 'package:muleshield_ai/config/app_theme.dart';
import 'package:muleshield_ai/core/formatters.dart';
import 'package:muleshield_ai/providers/app_providers.dart';
import 'package:muleshield_ai/shared/widgets.dart';

class ProfileScreen extends ConsumerWidget {
  const ProfileScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final auth = ref.watch(authProvider);
    final notifsAsync = ref.watch(notificationsProvider);

    return Scaffold(
      appBar: AppBar(title: const Text('Investigator Profile')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          SectionCard(
            child: Row(
              children: [
                CircleAvatar(
                  radius: 26,
                  backgroundColor: AppColors.cobalt.withValues(alpha: 0.25),
                  child: const Icon(Icons.person_outline, color: AppColors.iceBlue, size: 28),
                ),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(auth.fullName, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
                      const SizedBox(height: 2),
                      Text(auth.email, style: const TextStyle(fontSize: 12.5, color: AppColors.textSecondary)),
                      const SizedBox(height: 6),
                      StatusPill(label: auth.role.toUpperCase(), color: AppColors.iceBlue),
                    ],
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 14),
          SectionCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('Preferences & Connectivity', style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600)),
                const SizedBox(height: 6),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Real-Time Risk Alerts', style: TextStyle(fontSize: 13.5)),
                  subtitle: const Text('Receive live WebSocket and push notifications',
                      style: TextStyle(fontSize: 11.5, color: AppColors.textSecondary)),
                  value: auth.notificationsEnabled,
                  activeThumbColor: AppColors.electricBlue,
                  onChanged: (val) => ref.read(authProvider.notifier).toggleNotifications(val),
                ),
                const Divider(),
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  dense: true,
                  leading: const Icon(Icons.route_outlined, color: AppColors.iceBlue),
                  title: const Text('Open Money Flow Tracer', style: TextStyle(fontSize: 13.5)),
                  trailing: const Icon(Icons.chevron_right),
                  onTap: () => context.push('/tracing'),
                ),
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  dense: true,
                  leading: const Icon(Icons.dns_outlined, color: AppColors.textSecondary),
                  title: const Text('API Endpoint', style: TextStyle(fontSize: 13)),
                  subtitle: Text(AppConfig.baseUrl, style: const TextStyle(fontSize: 11.5, color: AppColors.textMuted)),
                ),
              ],
            ),
          ),
          const SizedBox(height: 14),
          SectionCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('Recent Notifications', style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600)),
                const SizedBox(height: 8),
                notifsAsync.when(
                  loading: () => const Center(child: CircularProgressIndicator()),
                  error: (e, _) => Text(e.toString(), style: const TextStyle(color: AppColors.riskCritical)),
                  data: (data) {
                    final items = List<Map<String, dynamic>>.from(data['items'] as List);
                    if (items.isEmpty) {
                      return const Text('No notifications yet.', style: TextStyle(color: AppColors.textSecondary));
                    }
                    return Column(
                      children: items.take(8).map((n) {
                        final isRead = (n['is_read'] as bool?) ?? false;
                        return ListTile(
                          contentPadding: EdgeInsets.zero,
                          dense: true,
                          leading: Icon(
                            Icons.notifications_none,
                            color: isRead ? AppColors.textMuted : AppColors.riskHigh,
                          ),
                          title: Text(n['title'] as String, style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600)),
                          subtitle: Text(
                            '${n['body']}\n${Formatters.shortTimestamp(n['created_at'] as String)}',
                            style: const TextStyle(fontSize: 11, color: AppColors.textSecondary),
                          ),
                          onTap: () async {
                            await ref.read(apiClientProvider).markNotificationRead(n['id'] as int);
                            ref.invalidate(notificationsProvider);
                            if (n['account_id'] != null && context.mounted) {
                              context.push('/account/${n['account_id']}');
                            }
                          },
                        );
                      }).toList(),
                    );
                  },
                ),
              ],
            ),
          ),
          const SizedBox(height: 20),
          OutlinedButton.icon(
            onPressed: () => ref.read(authProvider.notifier).logout(),
            icon: const Icon(Icons.logout, color: AppColors.riskCritical),
            label: const Text('Sign Out', style: TextStyle(color: AppColors.riskCritical)),
            style: OutlinedButton.styleFrom(
              side: BorderSide(color: AppColors.riskCritical.withValues(alpha: 0.5)),
              padding: const EdgeInsets.symmetric(vertical: 13),
            ),
          ),
          const SizedBox(height: 24),
        ],
      ),
    );
  }
}
