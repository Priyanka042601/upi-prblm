import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:muleshield_ai/config/app_theme.dart';
import 'package:muleshield_ai/core/formatters.dart';
import 'package:muleshield_ai/providers/app_providers.dart';
import 'package:muleshield_ai/shared/widgets.dart';

class AlertsScreen extends ConsumerStatefulWidget {
  const AlertsScreen({super.key});

  @override
  ConsumerState<AlertsScreen> createState() => _AlertsScreenState();
}

class _AlertsScreenState extends ConsumerState<AlertsScreen> {
  String _riskFilter = 'All';
  String _sortBy = 'risk_desc';
  bool _loading = true;
  String? _error;
  List<Map<String, dynamic>> _alerts = [];

  @override
  void initState() {
    super.initState();
    _loadAlerts();
  }

  Future<void> _loadAlerts() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final res = await ref.read(apiClientProvider).getAlerts(
            riskCategory: _riskFilter == 'All' ? null : _riskFilter,
            sortBy: _sortBy,
          );
      if (mounted) {
        setState(() {
          _alerts = List<Map<String, dynamic>>.from(res['items'] as List);
          _loading = false;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _error = e.toString();
          _loading = false;
        });
      }
    }
  }

  Future<void> _markReviewed(int alertId) async {
    try {
      await ref.read(apiClientProvider).updateAlert(alertId, status: 'reviewed');
      ref.read(liveRefreshTickProvider.notifier).state++;
      await _loadAlerts();
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.toString())));
      }
    }
  }

  Future<void> _showAssignSheet(Map<String, dynamic> alert) async {
    try {
      final investigators = await ref.read(investigatorsProvider.future);
      if (!mounted) return;
      final selectedId = await showModalBottomSheet<int>(
        context: context,
        backgroundColor: AppColors.surface,
        shape: const RoundedRectangleBorder(
          borderRadius: BorderRadius.vertical(top: Radius.circular(18)),
        ),
        builder: (ctx) => SafeArea(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Assign ${alert['alert_code']}',
                  style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600),
                ),
                const SizedBox(height: 10),
                ...investigators.map(
                  (u) => ListTile(
                    leading: const CircleAvatar(
                      backgroundColor: AppColors.deepBlueWash,
                      child: Icon(Icons.person_outline, color: AppColors.iceBlue),
                    ),
                    title: Text(u['full_name'] as String),
                    subtitle: Text('${u['role']} · ${u['email']}', style: const TextStyle(fontSize: 12)),
                    onTap: () => Navigator.pop(ctx, u['id'] as int),
                  ),
                ),
              ],
            ),
          ),
        ),
      );
      if (selectedId != null) {
        await ref.read(apiClientProvider).updateAlert(
              alert['id'] as int,
              assignedToUserId: selectedId,
              status: 'investigating',
            );
        await _loadAlerts();
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.toString())));
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    ref.listen(liveRefreshTickProvider, (_, __) => _loadAlerts());

    return Scaffold(
      appBar: AppBar(
        title: const Text('Risk Alerts'),
        actions: [
          PopupMenuButton<String>(
            initialValue: _sortBy,
            icon: const Icon(Icons.sort),
            tooltip: 'Sort alerts',
            onSelected: (val) {
              setState(() => _sortBy = val);
              _loadAlerts();
            },
            itemBuilder: (_) => const [
              PopupMenuItem(value: 'risk_desc', child: Text('Highest Risk First')),
              PopupMenuItem(value: 'date_desc', child: Text('Newest First')),
              PopupMenuItem(value: 'date_asc', child: Text('Oldest First')),
              PopupMenuItem(value: 'risk_asc', child: Text('Lowest Risk First')),
            ],
          ),
          IconButton(icon: const Icon(Icons.refresh), onPressed: _loadAlerts),
        ],
      ),
      body: Column(
        children: [
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
            child: Row(
              children: ['All', 'Critical', 'High', 'Medium'].map((cat) {
                final selected = _riskFilter == cat;
                return Padding(
                  padding: const EdgeInsets.only(right: 8),
                  child: FilterChip(
                    label: Text(cat),
                    selected: selected,
                    onSelected: (_) {
                      setState(() => _riskFilter = cat);
                      _loadAlerts();
                    },
                  ),
                );
              }).toList(),
            ),
          ),
          Expanded(
            child: _loading
                ? const Center(child: CircularProgressIndicator())
                : _error != null
                    ? AsyncErrorView(message: _error!, onRetry: _loadAlerts)
                    : _alerts.isEmpty
                        ? const EmptyStateView(
                            icon: Icons.verified_user_outlined,
                            title: 'No matching alerts',
                            subtitle: 'Adjust risk filters or run network scoring.',
                          )
                        : RefreshIndicator(
                            onRefresh: _loadAlerts,
                            child: ListView.separated(
                              padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
                              itemCount: _alerts.length,
                              separatorBuilder: (_, __) => const SizedBox(height: 10),
                              itemBuilder: (context, idx) => _buildAlertCard(_alerts[idx]),
                            ),
                          ),
          ),
        ],
      ),
    );
  }

  Widget _buildAlertCard(Map<String, dynamic> alert) {
    final status = (alert['status'] as String?) ?? 'open';
    final isReviewed = status == 'reviewed' || status == 'dismissed';
    final assignedName = alert['assigned_to_name'] as String?;

    return SectionCard(
      onTap: () => context.push('/account/${alert['account_id']}'),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Flexible(
                child: Text(
                  alert['account_id'] as String,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: AppColors.textPrimary),
                ),
              ),
              const SizedBox(width: 8),
              RiskBadge(
                category: alert['risk_category'] as String,
                score: alert['risk_score'] as int,
              ),
              const Spacer(),
              StatusPill(
                label: status.toUpperCase(),
                color: isReviewed ? AppColors.safeGreen : AppColors.iceBlue,
              ),
            ],
          ),
          const SizedBox(height: 8),
          Text(
            alert['explanation_summary'] as String,
            style: const TextStyle(fontSize: 12.5, color: AppColors.textSecondary, height: 1.35),
          ),
          const SizedBox(height: 10),
          Wrap(
            spacing: 14,
            runSpacing: 4,
            children: [
              Text(
                'Connected suspicious: ${alert['connected_suspicious_count']}',
                style: const TextStyle(fontSize: 11.5, color: AppColors.iceBlue),
              ),
              Text(
                Formatters.shortTimestamp(alert['detected_at'] as String),
                style: const TextStyle(fontSize: 11.5, color: AppColors.textMuted),
              ),
              if (assignedName != null)
                Text(
                  'Assigned: $assignedName',
                  style: const TextStyle(fontSize: 11.5, color: AppColors.textSecondary),
                ),
            ],
          ),
          const SizedBox(height: 10),
          Wrap(
            spacing: 8,
            runSpacing: 6,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              if (!isReviewed)
                OutlinedButton.icon(
                  onPressed: () => _markReviewed(alert['id'] as int),
                  icon: const Icon(Icons.check, size: 15),
                  label: const Text('Mark Reviewed', style: TextStyle(fontSize: 12)),
                  style: OutlinedButton.styleFrom(
                    foregroundColor: AppColors.iceBlue,
                    side: const BorderSide(color: AppColors.border),
                    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                  ),
                ),
              OutlinedButton.icon(
                onPressed: () => _showAssignSheet(alert),
                icon: const Icon(Icons.person_add_alt, size: 15),
                label: const Text('Assign', style: TextStyle(fontSize: 12)),
                style: OutlinedButton.styleFrom(
                  foregroundColor: AppColors.textPrimary,
                  side: const BorderSide(color: AppColors.border),
                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                ),
              ),
              TextButton(
                onPressed: () => context.push('/account/${alert['account_id']}'),
                child: const Text('Inspect →', style: TextStyle(fontSize: 12.5)),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
