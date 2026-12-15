import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:muleshield_ai/config/app_theme.dart';
import 'package:muleshield_ai/core/formatters.dart';
import 'package:muleshield_ai/providers/app_providers.dart';
import 'package:muleshield_ai/shared/widgets.dart';

class AccountInvestigationScreen extends ConsumerStatefulWidget {
  final String accountId;
  const AccountInvestigationScreen({super.key, required this.accountId});

  @override
  ConsumerState<AccountInvestigationScreen> createState() => _AccountInvestigationScreenState();
}

class _AccountInvestigationScreenState extends ConsumerState<AccountInvestigationScreen> {
  bool _loading = true;
  String? _error;
  Map<String, dynamic>? _detail;
  List<Map<String, dynamic>> _transactions = [];

  @override
  void initState() {
    super.initState();
    _loadAccount();
  }

  Future<void> _loadAccount() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final api = ref.read(apiClientProvider);
      final detail = await api.getAccountDetail(widget.accountId);
      final txs = await api.getAccountTransactions(widget.accountId);
      if (mounted) {
        setState(() {
          _detail = detail;
          _transactions = List<Map<String, dynamic>>.from(txs['items'] as List);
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

  Future<void> _openCreateCaseDialog() async {
    if (_detail == null) return;
    final titleCtrl = TextEditingController(text: 'Mule Investigation — ${widget.accountId}');
    final summary = (_detail!['explanation'] as Map?)?['summary']?.toString() ?? '';
    final summaryCtrl = TextEditingController(text: summary);
    String priority = (_detail!['risk_score'] as int) >= 85 ? 'Critical' : 'High';

    final created = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setModalState) => AlertDialog(
          backgroundColor: AppColors.surface,
          title: const Text('Create Investigation Case'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextField(
                  controller: titleCtrl,
                  decoration: const InputDecoration(labelText: 'Case Title'),
                ),
                const SizedBox(height: 12),
                DropdownButtonFormField<String>(
                  initialValue: priority,
                  decoration: const InputDecoration(labelText: 'Priority'),
                  items: ['Low', 'Medium', 'High', 'Critical']
                      .map((p) => DropdownMenuItem(value: p, child: Text(p)))
                      .toList(),
                  onChanged: (v) => setModalState(() => priority = v ?? 'High'),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: summaryCtrl,
                  maxLines: 3,
                  decoration: const InputDecoration(labelText: 'Summary'),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
            ElevatedButton(
              onPressed: () async {
                await ref.read(apiClientProvider).createCase(
                      title: titleCtrl.text.trim(),
                      primaryAccountId: widget.accountId,
                      priority: priority,
                      summary: summaryCtrl.text.trim(),
                      relatedAccounts: List<String>.from(_detail!['connected_suspicious_accounts'] as List),
                    );
                if (ctx.mounted) Navigator.pop(ctx, true);
              },
              child: const Text('Create Case'),
            ),
          ],
        ),
      ),
    );

    if (created == true && mounted) {
      ref.read(liveRefreshTickProvider.notifier).state++;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Investigation case created and logged in audit trail.')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text('Account · ${widget.accountId}'),
        actions: [
          IconButton(icon: const Icon(Icons.refresh), onPressed: _loadAccount),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? AsyncErrorView(message: _error!, onRetry: _loadAccount)
              : _detail == null
                  ? const SizedBox.shrink()
                  : ListView(
                      padding: const EdgeInsets.all(16),
                      children: [
                        _buildHeaderCard(_detail!),
                        const SizedBox(height: 14),
                        _buildMetricsGrid(_detail!),
                        const SizedBox(height: 14),
                        _buildActionButtons(),
                        const SizedBox(height: 14),
                        _buildExplanationCard(_detail!),
                        const SizedBox(height: 14),
                        _buildConnectedSuspiciousCard(_detail!),
                        const SizedBox(height: 14),
                        _buildTransactionsCard(),
                        const SizedBox(height: 24),
                      ],
                    ),
    );
  }

  Widget _buildHeaderCard(Map<String, dynamic> d) {
    final score = d['risk_score'] as int;
    final cat = d['risk_category'] as String;
    return SectionCard(
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(d['holder_name'] as String, style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700)),
                const SizedBox(height: 3),
                Text(
                  '${d['upi_handle']} · ${d['bank_code']} (${d['ifsc_code']})',
                  style: const TextStyle(fontSize: 12, color: AppColors.textSecondary),
                ),
                const SizedBox(height: 8),
                Wrap(
                  spacing: 8,
                  children: [
                    RiskBadge(category: cat, score: score),
                    StatusPill(label: (d['account_type'] as String).toUpperCase()),
                  ],
                ),
              ],
            ),
          ),
          Container(
            width: 64,
            height: 64,
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              color: AppColors.forRiskScore(score).withValues(alpha: 0.14),
              border: Border.all(color: AppColors.forRiskScore(score), width: 2.5),
            ),
            alignment: Alignment.center,
            child: Text(
              '$score',
              style: TextStyle(
                fontSize: 21,
                fontWeight: FontWeight.w700,
                color: AppColors.forRiskScore(score),
                fontFeatures: const [FontFeature.tabularFigures()],
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildMetricsGrid(Map<String, dynamic> d) {
    final avgFwd = d['avg_forwarding_time_minutes'];
    final metrics = [
      ('Total Incoming', '${Formatters.inr(d['total_incoming_amount'] as num)} (${d['incoming_tx_count']} tx)'),
      ('Total Outgoing', '${Formatters.inr(d['total_outgoing_amount'] as num)} (${d['outgoing_tx_count']} tx)'),
      ('Tx Frequency', '${d['tx_frequency_per_day']} / day'),
      ('Avg Forward Time', avgFwd != null ? '$avgFwd min' : 'N/A'),
      ('Connected Accounts', '${d['connected_accounts_count']}'),
      ('Flagged Neighbors', '${(d['connected_suspicious_accounts'] as List).length}'),
    ];

    return GridView.builder(
      shrinkWrap: true,
      physics: const NeverScrollableScrollPhysics(),
      itemCount: metrics.length,
      gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
        crossAxisCount: 2,
        mainAxisSpacing: 10,
        crossAxisSpacing: 10,
        childAspectRatio: 2.15,
      ),
      itemBuilder: (_, idx) => SectionCard(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Text(metrics[idx].$1, style: const TextStyle(fontSize: 11, color: AppColors.textSecondary)),
            Text(
              metrics[idx].$2,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(fontSize: 13.5, fontWeight: FontWeight.w600),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildActionButtons() {
    return Row(
      children: [
        Expanded(
          child: OutlinedButton.icon(
            onPressed: () => context.push('/tracing?accountId=${widget.accountId}'),
            icon: const Icon(Icons.route_outlined, size: 18),
            label: const Text('Trace Money Flow'),
            style: OutlinedButton.styleFrom(
              foregroundColor: AppColors.iceBlue,
              side: const BorderSide(color: AppColors.cobalt),
              padding: const EdgeInsets.symmetric(vertical: 12),
            ),
          ),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: ElevatedButton.icon(
            onPressed: _openCreateCaseDialog,
            icon: const Icon(Icons.add_task, size: 18),
            label: const Text('Open Case'),
          ),
        ),
      ],
    );
  }

  Widget _buildExplanationCard(Map<String, dynamic> d) {
    final expl = Map<String, dynamic>.from(d['explanation'] as Map? ?? {});
    final items = List<Map<String, dynamic>>.from((expl['evidence_items'] as List?) ?? []);

    return SectionCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text('Model Risk Indicators (Explainability)', style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600)),
          const SizedBox(height: 8),
          if (items.isEmpty)
            const Text('No evidence items available.', style: TextStyle(color: AppColors.textSecondary, fontSize: 12.5))
          else
            ...items.map(
              (item) => Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Icon(
                      Icons.circle,
                      size: 8,
                      color: AppColors.forRiskCategory((item['severity'] as String?) ?? 'low'),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            item['indicator'] as String,
                            style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600),
                          ),
                          Text(
                            item['detail'] as String,
                            style: const TextStyle(fontSize: 12, color: AppColors.textSecondary),
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
            ),
          if (expl['disclaimer'] != null)
            Text(
              expl['disclaimer'] as String,
              style: const TextStyle(fontSize: 11, color: AppColors.textMuted),
            ),
        ],
      ),
    );
  }

  Widget _buildConnectedSuspiciousCard(Map<String, dynamic> d) {
    final susp = List<String>.from((d['connected_suspicious_accounts'] as List?) ?? []);
    if (susp.isEmpty) return const SizedBox.shrink();
    return SectionCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text('Connected Suspicious Accounts', style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600)),
          const SizedBox(height: 10),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: susp
                .map(
                  (id) => ActionChip(
                    avatar: const Icon(Icons.warning_amber_rounded, size: 15, color: AppColors.riskHigh),
                    label: Text(id),
                    onPressed: () => context.push('/account/$id'),
                  ),
                )
                .toList(),
          ),
        ],
      ),
    );
  }

  Widget _buildTransactionsCard() {
    return SectionCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Transaction Ledger (${_transactions.length})', style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600)),
          const SizedBox(height: 10),
          if (_transactions.isEmpty)
            const Text('No transactions recorded.', style: TextStyle(color: AppColors.textSecondary, fontSize: 12.5))
          else
            ..._transactions.take(25).map((tx) {
              final isIncoming = tx['direction'] == 'incoming';
              final peer = isIncoming ? tx['sender_account_id'] : tx['receiver_account_id'];
              return ListTile(
                dense: true,
                contentPadding: EdgeInsets.zero,
                leading: CircleAvatar(
                  radius: 15,
                  backgroundColor: (isIncoming ? AppColors.safeGreen : AppColors.riskHigh).withValues(alpha: 0.14),
                  child: Icon(
                    isIncoming ? Icons.arrow_downward : Icons.arrow_upward,
                    size: 16,
                    color: isIncoming ? AppColors.safeGreen : AppColors.riskHigh,
                  ),
                ),
                title: Text(
                  '${isIncoming ? 'From' : 'To'} $peer',
                  style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600),
                ),
                subtitle: Text(
                  '${tx['reference_note'] ?? 'UPI'} · ${Formatters.shortTimestamp(tx['timestamp'] as String)}',
                  style: const TextStyle(fontSize: 11.5, color: AppColors.textSecondary),
                ),
                trailing: Text(
                  '${isIncoming ? '+' : '-'}${Formatters.inr(tx['amount'] as num)}',
                  style: TextStyle(
                    fontWeight: FontWeight.w700,
                    fontSize: 13,
                    color: isIncoming ? AppColors.safeGreen : AppColors.textPrimary,
                    fontFeatures: const [FontFeature.tabularFigures()],
                  ),
                ),
              );
            }),
        ],
      ),
    );
  }
}
