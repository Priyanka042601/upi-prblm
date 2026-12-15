import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:muleshield_ai/config/app_theme.dart';
import 'package:muleshield_ai/core/formatters.dart';
import 'package:muleshield_ai/providers/app_providers.dart';
import 'package:muleshield_ai/shared/widgets.dart';

class MoneyTracingScreen extends ConsumerStatefulWidget {
  final String? initialAccountId;
  const MoneyTracingScreen({super.key, this.initialAccountId});

  @override
  ConsumerState<MoneyTracingScreen> createState() => _MoneyTracingScreenState();
}

class _MoneyTracingScreenState extends ConsumerState<MoneyTracingScreen> {
  final TextEditingController _accountCtrl = TextEditingController();
  bool _loading = false;
  String? _error;
  double _minAmount = 0;
  int _maxHops = 3;
  DateTimeRange? _dateRange;
  Map<String, dynamic>? _traceData;
  List<Map<String, dynamic>> _suggestedAccounts = [];

  @override
  void initState() {
    super.initState();
    if (widget.initialAccountId != null && widget.initialAccountId!.isNotEmpty) {
      _accountCtrl.text = widget.initialAccountId!;
      Future.microtask(_runTrace);
    } else {
      Future.microtask(_loadSuggested);
    }
  }

  @override
  void dispose() {
    _accountCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadSuggested() async {
    try {
      final res = await ref.read(apiClientProvider).getAccounts();
      final items = List<Map<String, dynamic>>.from(res['items'] as List);
      if (mounted && items.isNotEmpty) {
        setState(() => _suggestedAccounts = items.take(8).toList());
        if (_accountCtrl.text.isEmpty) {
          _accountCtrl.text = items.first['account_id'] as String;
          _runTrace();
        }
      }
    } catch (_) {}
  }

  Future<void> _runTrace() async {
    final accId = _accountCtrl.text.trim();
    if (accId.isEmpty) return;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final data = await ref.read(apiClientProvider).traceMoneyFlow(
            accId,
            minAmount: _minAmount > 0 ? _minAmount : null,
            maxHops: _maxHops,
            startDate: _dateRange?.start.toUtc().toIso8601String(),
            endDate: _dateRange?.end.toUtc().toIso8601String(),
          );
      if (mounted) {
        setState(() {
          _traceData = data;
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

  Future<void> _pickDateRange() async {
    final now = DateTime.now();
    final picked = await showDateRangePicker(
      context: context,
      firstDate: DateTime(2025, 1, 1),
      lastDate: now.add(const Duration(days: 30)),
      initialDateRange: _dateRange,
    );
    if (picked != null) {
      setState(() => _dateRange = picked);
      _runTrace();
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Money Flow Tracer')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          SectionCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: TextField(
                        controller: _accountCtrl,
                        decoration: const InputDecoration(
                          labelText: 'Account ID (e.g., ACC-1001)',
                          prefixIcon: Icon(Icons.search, size: 18),
                        ),
                        onSubmitted: (_) => _runTrace(),
                      ),
                    ),
                    const SizedBox(width: 10),
                    ElevatedButton(
                      onPressed: _loading ? null : _runTrace,
                      child: const Text('Trace'),
                    ),
                  ],
                ),
                if (_suggestedAccounts.isNotEmpty) ...[
                  const SizedBox(height: 10),
                  SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    child: Row(
                      children: _suggestedAccounts.map((a) {
                        final id = a['account_id'] as String;
                        return Padding(
                          padding: const EdgeInsets.only(right: 6),
                          child: ActionChip(
                            label: Text('$id (${a['risk_score']})', style: const TextStyle(fontSize: 11)),
                            onPressed: () {
                              _accountCtrl.text = id;
                              _runTrace();
                            },
                          ),
                        );
                      }).toList(),
                    ),
                  ),
                ],
                const SizedBox(height: 12),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    PopupMenuButton<double>(
                      onSelected: (v) {
                        setState(() => _minAmount = v);
                        _runTrace();
                      },
                      itemBuilder: (_) => const [
                        PopupMenuItem(value: 0, child: Text('Min Amount: Any')),
                        PopupMenuItem(value: 5000, child: Text('>= ₹5,000')),
                        PopupMenuItem(value: 15000, child: Text('>= ₹15,000')),
                        PopupMenuItem(value: 25000, child: Text('>= ₹25,000')),
                      ],
                      child: Chip(
                        label: Text(_minAmount > 0 ? '>= ${Formatters.inr(_minAmount)}' : 'Amount: Any'),
                      ),
                    ),
                    PopupMenuButton<int>(
                      onSelected: (v) {
                        setState(() => _maxHops = v);
                        _runTrace();
                      },
                      itemBuilder: (_) => const [
                        PopupMenuItem(value: 1, child: Text('1 Hop')),
                        PopupMenuItem(value: 2, child: Text('2 Hops')),
                        PopupMenuItem(value: 3, child: Text('3 Hops')),
                        PopupMenuItem(value: 4, child: Text('4 Hops')),
                      ],
                      child: Chip(label: Text('Depth: $_maxHops hops')),
                    ),
                    ActionChip(
                      avatar: const Icon(Icons.date_range, size: 15, color: AppColors.iceBlue),
                      label: Text(
                        _dateRange == null
                            ? 'Time Range: All'
                            : '${_dateRange!.start.month}/${_dateRange!.start.day} - ${_dateRange!.end.month}/${_dateRange!.end.day}',
                      ),
                      onPressed: _pickDateRange,
                    ),
                    if (_dateRange != null)
                      IconButton(
                        icon: const Icon(Icons.clear, size: 18),
                        onPressed: () {
                          setState(() => _dateRange = null);
                          _runTrace();
                        },
                      ),
                  ],
                ),
              ],
            ),
          ),
          const SizedBox(height: 14),
          if (_loading)
            const Padding(
              padding: EdgeInsets.all(32),
              child: Center(child: CircularProgressIndicator()),
            )
          else if (_error != null)
            AsyncErrorView(message: _error!, onRetry: _runTrace)
          else if (_traceData != null) ...[
            _buildObservedSection(_traceData!),
            const SizedBox(height: 14),
            _buildInferredSection(_traceData!),
          ],
        ],
      ),
    );
  }

  Widget _buildObservedSection(Map<String, dynamic> data) {
    final transfers = List<Map<String, dynamic>>.from(data['observed_transfers'] as List);
    return SectionCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Expanded(
                child: Text(
                  'Observed Transaction Paths',
                  style: TextStyle(fontSize: 14.5, fontWeight: FontWeight.w600),
                ),
              ),
              StatusPill(label: '${transfers.length} LEDGER EDGES', color: AppColors.iceBlue),
            ],
          ),
          const SizedBox(height: 4),
          const Text(
            'Direct transfers ordered chronologically across upstream inflows and downstream hops.',
            style: TextStyle(fontSize: 11.5, color: AppColors.textSecondary),
          ),
          const SizedBox(height: 12),
          if (transfers.isEmpty)
            const Text('No transfers match the selected filters.', style: TextStyle(color: AppColors.textMuted))
          else
            ...transfers.take(35).map((tx) {
              final hop = tx['hop_sequence'] as int;
              final isDown = tx['flow_direction'] == 'downstream';
              return Container(
                margin: const EdgeInsets.only(bottom: 8),
                padding: const EdgeInsets.all(10),
                decoration: BoxDecoration(
                  color: AppColors.midnight,
                  borderRadius: BorderRadius.circular(10),
                  border: Border.all(color: AppColors.border),
                ),
                child: Row(
                  children: [
                    StatusPill(
                      label: isDown ? 'HOP +$hop' : 'HOP $hop',
                      color: isDown ? AppColors.riskHigh : AppColors.electricBlue,
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            '${tx['source_account']} → ${tx['destination_account']}',
                            style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600),
                          ),
                          Text(
                            '${Formatters.shortTimestamp(tx['timestamp'] as String)} · ${tx['reference_note'] ?? 'UPI'}',
                            style: const TextStyle(fontSize: 11, color: AppColors.textSecondary),
                          ),
                        ],
                      ),
                    ),
                    Text(
                      Formatters.inr(tx['amount'] as num),
                      style: const TextStyle(
                        fontSize: 13,
                        fontWeight: FontWeight.w700,
                        color: AppColors.textPrimary,
                        fontFeatures: [FontFeature.tabularFigures()],
                      ),
                    ),
                  ],
                ),
              );
            }),
        ],
      ),
    );
  }

  Widget _buildInferredSection(Map<String, dynamic> data) {
    final inferred = List<Map<String, dynamic>>.from(data['inferred_suspicious_relationships'] as List);
    return SectionCard(
      borderColor: AppColors.riskHigh.withValues(alpha: 0.45),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Expanded(
                child: Text(
                  'Inferred Suspicious Relationships',
                  style: TextStyle(fontSize: 14.5, fontWeight: FontWeight.w600),
                ),
              ),
              StatusPill(label: '${inferred.length} MODEL INFERRED', color: AppColors.riskHigh),
            ],
          ),
          const SizedBox(height: 4),
          const Text(
            'GraphSAGE & community-cluster associations requiring analyst verification (not confirmed fraud).',
            style: TextStyle(fontSize: 11.5, color: AppColors.textSecondary),
          ),
          const SizedBox(height: 12),
          if (inferred.isEmpty)
            const Text('No suspicious cluster associations inferred for this account.',
                style: TextStyle(color: AppColors.textMuted, fontSize: 12.5))
          else
            ...inferred.map((rel) {
              final relatedId = rel['related_account'] as String;
              return ListTile(
                contentPadding: EdgeInsets.zero,
                dense: true,
                onTap: () => context.push('/account/$relatedId'),
                leading: const Icon(Icons.hub_outlined, color: AppColors.riskHigh, size: 20),
                title: Row(
                  children: [
                    Text(relatedId, style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13)),
                    const SizedBox(width: 8),
                    StatusPill(
                      label: 'Risk ${rel['related_risk_score']}',
                      color: AppColors.forRiskScore(rel['related_risk_score'] as int),
                    ),
                  ],
                ),
                subtitle: Text(
                  rel['rationale'] as String,
                  style: const TextStyle(fontSize: 11.5, color: AppColors.textSecondary),
                ),
                trailing: const Icon(Icons.chevron_right, color: AppColors.textMuted),
              );
            }),
        ],
      ),
    );
  }
}
