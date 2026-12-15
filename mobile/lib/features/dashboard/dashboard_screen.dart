import 'package:fl_chart/fl_chart.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:muleshield_ai/config/app_theme.dart';
import 'package:muleshield_ai/core/formatters.dart';
import 'package:muleshield_ai/providers/app_providers.dart';
import 'package:muleshield_ai/shared/widgets.dart';

class DashboardScreen extends ConsumerStatefulWidget {
  const DashboardScreen({super.key});

  @override
  ConsumerState<DashboardScreen> createState() => _DashboardScreenState();
}

class _DashboardScreenState extends ConsumerState<DashboardScreen> {
  bool _simRunning = false;
  bool _simBusy = false;

  @override
  void initState() {
    super.initState();
    Future.microtask(_loadSimStatus);
  }

  Future<void> _loadSimStatus() async {
    try {
      final st = await ref.read(apiClientProvider).getSimulationStatus();
      if (mounted) {
        setState(() => _simRunning = (st['running'] as bool?) ?? false);
      }
    } catch (_) {}
  }

  Future<void> _toggleSimulation() async {
    setState(() => _simBusy = true);
    try {
      final api = ref.read(apiClientProvider);
      final st = _simRunning ? await api.stopSimulation() : await api.startSimulation();
      if (mounted) {
        setState(() => _simRunning = (st['running'] as bool?) ?? false);
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.toString())));
      }
    } finally {
      if (mounted) setState(() => _simBusy = false);
    }
  }

  Future<void> _stepSimulation() async {
    setState(() => _simBusy = true);
    try {
      final res = await ref.read(apiClientProvider).stepSimulation();
      ref.read(liveRefreshTickProvider.notifier).state++;
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
              'Simulated ${res['transaction_id']} · Alerts created: ${res['alerts_created']}',
            ),
          ),
        );
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.toString())));
      }
    } finally {
      if (mounted) setState(() => _simBusy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final summaryAsync = ref.watch(dashboardSummaryProvider);
    final trendsAsync = ref.watch(fraudTrendsProvider);
    final metricsAsync = ref.watch(modelMetricsProvider);
    final auth = ref.watch(authProvider);

    return Scaffold(
      appBar: AppBar(
        toolbarHeight: 76,
        titleSpacing: 16,
        centerTitle: false,
        title: const Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'Smurfer',
              style: TextStyle(
                fontSize: 22,
                fontWeight: FontWeight.w700,
                color: AppColors.textPrimary,
                letterSpacing: -0.4,
                height: 1.15,
              ),
            ),
            SizedBox(height: 2),
            Text(
              'UPI Risk & Investigation',
              style: TextStyle(
                fontSize: 12.5,
                fontWeight: FontWeight.w400,
                color: AppColors.textMuted,
              ),
            ),
          ],
        ),
        actions: [
          Padding(
            padding: const EdgeInsets.only(right: 12),
            child: Container(
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: AppColors.surface,
                border: Border.all(color: AppColors.border),
              ),
              child: IconButton(
                tooltip: 'Refresh dashboard',
                icon: const Icon(Icons.refresh, size: 20),
                onPressed: () {
                  ref.invalidate(dashboardSummaryProvider);
                  ref.invalidate(fraudTrendsProvider);
                },
              ),
            ),
          ),
        ],
      ),
      body: summaryAsync.when(
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (err, _) => AsyncErrorView(
          message: err.toString(),
          onRetry: () => ref.invalidate(dashboardSummaryProvider),
        ),
        data: (summary) {
          final kpis = Map<String, dynamic>.from(summary['kpis'] as Map);
          final dist = Map<String, dynamic>.from(summary['risk_distribution'] as Map);
          final recentAlerts = List<Map<String, dynamic>>.from(summary['recent_alerts'] as List);
          final recentCases = List<Map<String, dynamic>>.from(summary['recent_investigations'] as List);

          return RefreshIndicator(
            onRefresh: () async {
              ref.invalidate(dashboardSummaryProvider);
              ref.invalidate(fraudTrendsProvider);
            },
            child: ListView(
              padding: const EdgeInsets.all(16),
              children: [
                const SyntheticNoticeBar(),
                const SizedBox(height: 14),
                if (auth.isAdmin) ...[
                  _buildSimulationControls(),
                  const SizedBox(height: 14),
                ],
                _buildKpiGrid(kpis),
                const SizedBox(height: 16),
                trendsAsync.when(
                  loading: () => const SectionCard(
                    child: SizedBox(height: 190, child: Center(child: CircularProgressIndicator())),
                  ),
                  error: (_, __) => const SizedBox.shrink(),
                  data: (trendData) => _buildTrendChart(
                    List<Map<String, dynamic>>.from(trendData['series'] as List),
                  ),
                ),
                const SizedBox(height: 16),
                _buildRiskDistributionCard(dist),
                const SizedBox(height: 16),
                metricsAsync.when(
                  loading: () => const SizedBox.shrink(),
                  error: (_, __) => const SizedBox.shrink(),
                  data: (report) => _buildModelBenchmarkCard(report),
                ),
                const SizedBox(height: 16),
                _buildRecentAlerts(context, recentAlerts),
                const SizedBox(height: 16),
                _buildRecentInvestigations(context, recentCases),
                const SizedBox(height: 24),
              ],
            ),
          );
        },
      ),
    );
  }

  Widget _buildSimulationControls() {
    return SectionCard(
      borderColor: AppColors.cobalt.withValues(alpha: 0.45),
      child: Row(
        children: [
          Container(
            width: 10,
            height: 10,
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              color: _simRunning ? AppColors.safeGreen : AppColors.textMuted,
            ),
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'Transaction Simulator',
                  style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w600),
                ),
                Text(
                  _simRunning ? 'Streaming synthetic UPI ticks' : 'Idle · Admin manual or live stream',
                  style: const TextStyle(fontSize: 11.5, color: AppColors.textSecondary),
                ),
              ],
            ),
          ),
          OutlinedButton(
            onPressed: _simBusy ? null : _stepSimulation,
            style: OutlinedButton.styleFrom(
              foregroundColor: AppColors.iceBlue,
              side: const BorderSide(color: AppColors.border),
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
            ),
            child: const Text('Step', style: TextStyle(fontSize: 12)),
          ),
          const SizedBox(width: 8),
          ElevatedButton(
            onPressed: _simBusy ? null : _toggleSimulation,
            style: ElevatedButton.styleFrom(
              backgroundColor: _simRunning ? AppColors.riskCritical : AppColors.cobalt,
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
            ),
            child: Text(_simRunning ? 'Stop' : 'Start', style: const TextStyle(fontSize: 12)),
          ),
        ],
      ),
    );
  }

  Widget _buildKpiGrid(Map<String, dynamic> kpis) {
    final items = [
      ('Accounts Monitored', '${kpis['total_accounts_monitored']}', Icons.account_balance_outlined, AppColors.iceBlue),
      ('Tx Analysed', Formatters.compactNumber(kpis['transactions_analysed'] as num), Icons.swap_horiz, AppColors.electricBlue),
      ('Suspicious Accounts', '${kpis['suspicious_accounts_detected']}', Icons.warning_amber_rounded, AppColors.riskHigh),
      ('Active Mule Rings', '${kpis['active_mule_networks']}', Icons.hub_outlined, AppColors.riskCritical),
      ('Open Investigations', '${kpis['open_investigations']}', Icons.folder_open_outlined, AppColors.iceBlue),
      ('High-Risk Alerts', '${kpis['high_risk_alerts']}', Icons.notifications_active_outlined, AppColors.riskCritical),
    ];

    return GridView.builder(
      shrinkWrap: true,
      physics: const NeverScrollableScrollPhysics(),
      itemCount: items.length,
      gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
        crossAxisCount: 2,
        mainAxisSpacing: 10,
        crossAxisSpacing: 10,
        childAspectRatio: 1.65,
      ),
      itemBuilder: (context, idx) {
        final (label, val, icon, accent) = items[idx];
        return SectionCard(
          padding: const EdgeInsets.all(13),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  Expanded(
                    child: Text(
                      label,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(fontSize: 11.5, color: AppColors.textSecondary),
                    ),
                  ),
                  Icon(icon, size: 17, color: accent),
                ],
              ),
              Text(
                val,
                style: const TextStyle(
                  fontSize: 22,
                  fontWeight: FontWeight.w700,
                  color: AppColors.textPrimary,
                  fontFeatures: [FontFeature.tabularFigures()],
                ),
              ),
            ],
          ),
        );
      },
    );
  }

  Widget _buildTrendChart(List<Map<String, dynamic>> series) {
    if (series.isEmpty) return const SizedBox.shrink();
    final recent = series.length > 14 ? series.sublist(series.length - 14) : series;

    final totalSpots = <FlSpot>[];
    final flaggedSpots = <FlSpot>[];
    for (var i = 0; i < recent.length; i++) {
      totalSpots.add(FlSpot(i.toDouble(), (recent[i]['total_transactions'] as num).toDouble()));
      flaggedSpots.add(FlSpot(i.toDouble(), (recent[i]['flagged_transactions'] as num).toDouble()));
    }

    return SectionCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text(
            'Daily Transaction & Flagged Activity',
            style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600),
          ),
          const SizedBox(height: 16),
          SizedBox(
            height: 170,
            child: LineChart(
              LineChartData(
                gridData: FlGridData(
                  show: true,
                  drawVerticalLine: false,
                  getDrawingHorizontalLine: (_) => const FlLine(color: AppColors.border, strokeWidth: 0.7),
                ),
                borderData: FlBorderData(show: false),
                titlesData: FlTitlesData(
                  topTitles: const AxisTitles(sideTitles: SideTitles(showTitles: false)),
                  rightTitles: const AxisTitles(sideTitles: SideTitles(showTitles: false)),
                  leftTitles: AxisTitles(
                    sideTitles: SideTitles(
                      showTitles: true,
                      reservedSize: 34,
                      getTitlesWidget: (val, _) => Text(
                        val.toInt().toString(),
                        style: const TextStyle(fontSize: 10, color: AppColors.textMuted),
                      ),
                    ),
                  ),
                  bottomTitles: AxisTitles(
                    sideTitles: SideTitles(
                      showTitles: true,
                      interval: (recent.length / 4).clamp(1, 5).toDouble(),
                      getTitlesWidget: (val, _) {
                        final idx = val.toInt();
                        if (idx < 0 || idx >= recent.length) return const SizedBox.shrink();
                        final d = (recent[idx]['date'] as String).substring(5);
                        return Padding(
                          padding: const EdgeInsets.only(top: 6),
                          child: Text(d, style: const TextStyle(fontSize: 10, color: AppColors.textMuted)),
                        );
                      },
                    ),
                  ),
                ),
                lineBarsData: [
                  LineChartBarData(
                    spots: totalSpots,
                    isCurved: true,
                    color: AppColors.electricBlue,
                    barWidth: 2.4,
                    dotData: const FlDotData(show: false),
                    belowBarData: BarAreaData(
                      show: true,
                      color: AppColors.electricBlue.withValues(alpha: 0.12),
                    ),
                  ),
                  LineChartBarData(
                    spots: flaggedSpots,
                    isCurved: true,
                    color: AppColors.riskHigh,
                    barWidth: 2.2,
                    dotData: const FlDotData(show: false),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildRiskDistributionCard(Map<String, dynamic> dist) {
    final cats = ['Low', 'Medium', 'High', 'Critical'];
    final colors = [AppColors.electricBlue, AppColors.riskMedium, AppColors.riskHigh, AppColors.riskCritical];
    final maxVal = cats
        .map((c) => (dist[c] as num? ?? 0).toDouble())
        .fold<double>(1, (a, b) => a > b ? a : b);

    return SectionCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text('Account Risk Distribution', style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600)),
          const SizedBox(height: 14),
          SizedBox(
            height: 145,
            child: BarChart(
              BarChartData(
                alignment: BarChartAlignment.spaceAround,
                maxY: maxVal * 1.15,
                gridData: FlGridData(
                  show: true,
                  drawVerticalLine: false,
                  getDrawingHorizontalLine: (_) => const FlLine(color: AppColors.border, strokeWidth: 0.7),
                ),
                borderData: FlBorderData(show: false),
                titlesData: FlTitlesData(
                  topTitles: const AxisTitles(sideTitles: SideTitles(showTitles: false)),
                  rightTitles: const AxisTitles(sideTitles: SideTitles(showTitles: false)),
                  leftTitles: AxisTitles(
                    sideTitles: SideTitles(
                      showTitles: true,
                      reservedSize: 34,
                      getTitlesWidget: (v, _) => Text(
                        v.toInt().toString(),
                        style: const TextStyle(fontSize: 10, color: AppColors.textMuted),
                      ),
                    ),
                  ),
                  bottomTitles: AxisTitles(
                    sideTitles: SideTitles(
                      showTitles: true,
                      getTitlesWidget: (val, _) {
                        final idx = val.toInt();
                        if (idx < 0 || idx >= cats.length) return const SizedBox.shrink();
                        return Padding(
                          padding: const EdgeInsets.only(top: 6),
                          child: Text(
                            '${cats[idx]} (${dist[cats[idx]] ?? 0})',
                            style: const TextStyle(fontSize: 10.5, color: AppColors.textSecondary),
                          ),
                        );
                      },
                    ),
                  ),
                ),
                barGroups: List.generate(cats.length, (i) {
                  final v = (dist[cats[i]] as num? ?? 0).toDouble();
                  return BarChartGroupData(
                    x: i,
                    barRods: [
                      BarChartRodData(
                        toY: v,
                        color: colors[i],
                        width: 24,
                        borderRadius: const BorderRadius.vertical(top: Radius.circular(6)),
                      ),
                    ],
                  );
                }),
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildModelBenchmarkCard(Map<String, dynamic> report) {
    final rawModels = report['models'];
    if (rawModels is! Map || rawModels.isEmpty) return const SizedBox.shrink();
    final models = Map<String, dynamic>.from(rawModels);

    final entries = [
      ('GraphSAGE (Primary)', models['graphsage']),
      ('GAT', models['gat']),
      ('XGBoost', models['xgboost']),
      ('Logistic Regression', models['logistic_regression']),
    ];

    return SectionCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text('Offline Model Benchmark (Held-Out Test)', style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600)),
          const SizedBox(height: 10),
          ...entries.where((e) => e.$2 != null).map((entry) {
            final m = Map<String, dynamic>.from(entry.$2 as Map);
            return Padding(
              padding: const EdgeInsets.symmetric(vertical: 5),
              child: Row(
                children: [
                  Expanded(
                    flex: 3,
                    child: Text(entry.$1, style: const TextStyle(fontSize: 12.5, color: AppColors.textPrimary)),
                  ),
                  Expanded(
                    flex: 4,
                    child: Text(
                      'PR-AUC ${m['pr_auc']} · F1 ${m['f1_score']} · FPR ${m['false_positive_rate']}',
                      textAlign: TextAlign.right,
                      style: const TextStyle(
                        fontSize: 11.5,
                        color: AppColors.iceBlue,
                        fontFeatures: [FontFeature.tabularFigures()],
                      ),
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

  Widget _buildRecentAlerts(BuildContext context, List<Map<String, dynamic>> alerts) {
    return SectionCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              const Text('Top Risk Alerts', style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600)),
              TextButton(
                onPressed: () => context.go('/alerts'),
                child: const Text('View all'),
              ),
            ],
          ),
          if (alerts.isEmpty)
            const Padding(
              padding: EdgeInsets.symmetric(vertical: 12),
              child: Text('No alerts triggered yet.', style: TextStyle(color: AppColors.textSecondary, fontSize: 12.5)),
            )
          else
            ...alerts.take(4).map((a) {
              return ListTile(
                contentPadding: EdgeInsets.zero,
                dense: true,
                onTap: () => context.push('/account/${a['account_id']}'),
                title: Row(
                  children: [
                    Flexible(
                      child: Text(
                        a['account_id'] as String,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13.5),
                      ),
                    ),
                    const SizedBox(width: 8),
                    RiskBadge(
                      category: a['risk_category'] as String,
                      score: a['risk_score'] as int,
                    ),
                  ],
                ),
                subtitle: Text(
                  a['explanation_summary'] as String,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(color: AppColors.textSecondary, fontSize: 12),
                ),
                trailing: const Icon(Icons.chevron_right, color: AppColors.textMuted),
              );
            }),
        ],
      ),
    );
  }

  Widget _buildRecentInvestigations(BuildContext context, List<Map<String, dynamic>> cases) {
    return SectionCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              const Text('Recent Investigations', style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600)),
              TextButton(
                onPressed: () => context.go('/cases'),
                child: const Text('Manage'),
              ),
            ],
          ),
          if (cases.isEmpty)
            const Padding(
              padding: EdgeInsets.symmetric(vertical: 12),
              child: Text('No investigation cases open.', style: TextStyle(color: AppColors.textSecondary, fontSize: 12.5)),
            )
          else
            ...cases.take(4).map((c) {
              return ListTile(
                contentPadding: EdgeInsets.zero,
                dense: true,
                onTap: () => context.go('/cases'),
                title: Text(c['title'] as String, style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w500)),
                subtitle: Text(
                  '${c['case_number']} · ${c['primary_account_id']}',
                  style: const TextStyle(fontSize: 11.5, color: AppColors.textSecondary),
                ),
                trailing: StatusPill(label: c['status'] as String),
              );
            }),
        ],
      ),
    );
  }
}
