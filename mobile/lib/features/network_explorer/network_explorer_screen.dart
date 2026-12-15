import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:muleshield_ai/config/app_theme.dart';
import 'package:muleshield_ai/core/formatters.dart';
import 'package:muleshield_ai/providers/app_providers.dart';
import 'package:muleshield_ai/shared/widgets.dart';

class NetworkExplorerScreen extends ConsumerStatefulWidget {
  const NetworkExplorerScreen({super.key});

  @override
  ConsumerState<NetworkExplorerScreen> createState() => _NetworkExplorerScreenState();
}

class _NetworkExplorerScreenState extends ConsumerState<NetworkExplorerScreen> {
  final TransformationController _transformCtrl = TransformationController();
  bool _loading = true;
  String? _error;

  bool _onlySuspicious = false;
  double _minAmount = 0;
  String? _selectedRingId;
  String? _selectedNodeId;

  List<Map<String, dynamic>> _nodes = [];
  List<Map<String, dynamic>> _edges = [];
  List<Map<String, dynamic>> _rings = [];
  Map<String, Offset> _positions = {};

  static const double _canvasSize = 1100.0;

  @override
  void initState() {
    super.initState();
    _loadGraph();
  }

  @override
  void dispose() {
    _transformCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadGraph() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final res = await ref.read(apiClientProvider).getNetworkGraph(
            minAmount: _minAmount > 0 ? _minAmount : null,
            onlySuspicious: _onlySuspicious,
            maxNodes: 65,
          );
      final nodes = List<Map<String, dynamic>>.from(res['nodes'] as List);
      final edges = List<Map<String, dynamic>>.from(res['edges'] as List);
      final rings = List<Map<String, dynamic>>.from(res['mule_rings'] as List);

      final positions = _computeLayout(nodes, edges, rings);
      if (mounted) {
        setState(() {
          _nodes = nodes;
          _edges = edges;
          _rings = rings;
          _positions = positions;
          if (_selectedNodeId != null && !nodes.any((n) => n['account_id'] == _selectedNodeId)) {
            _selectedNodeId = null;
          }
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

  Map<String, Offset> _computeLayout(
    List<Map<String, dynamic>> nodes,
    List<Map<String, dynamic>> edges,
    List<Map<String, dynamic>> rings,
  ) {
    final pos = <String, Offset>{};
    if (nodes.isEmpty) return pos;

    final center = const Offset(_canvasSize / 2, _canvasSize / 2);

    // Place ring clusters in inner rings and remaining accounts in outer concentric orbits
    final ringMembers = <String, int>{};
    for (var rIdx = 0; rIdx < rings.length; rIdx++) {
      final members = List<String>.from(rings[rIdx]['account_ids'] as List);
      final clusterAngle = (2 * math.pi * rIdx) / math.max(1, rings.length);
      final clusterCenter = Offset(
        center.dx + 210 * math.cos(clusterAngle),
        center.dy + 210 * math.sin(clusterAngle),
      );
      for (var mIdx = 0; mIdx < members.length; mIdx++) {
        final aid = members[mIdx];
        ringMembers[aid] = rIdx;
        final localAngle = (2 * math.pi * mIdx) / math.max(1, members.length);
        pos[aid] = Offset(
          clusterCenter.dx + 68 * math.cos(localAngle),
          clusterCenter.dy + 68 * math.sin(localAngle),
        );
      }
    }

    final unplaced = nodes.where((n) => !pos.containsKey(n['account_id'])).toList();
    for (var i = 0; i < unplaced.length; i++) {
      final aid = unplaced[i]['account_id'] as String;
      final isSusp = (unplaced[i]['is_suspicious'] as bool?) ?? false;
      final radius = isSusp ? 330.0 : 445.0;
      final angle = (2 * math.pi * i) / math.max(1, unplaced.length);
      pos[aid] = Offset(
        center.dx + radius * math.cos(angle),
        center.dy + radius * math.sin(angle),
      );
    }

    // Light spring relaxation (12 iterations) so connected accounts pull closer cleanly
    for (var iter = 0; iter < 12; iter++) {
      for (final edge in edges) {
        final u = edge['source'] as String;
        final v = edge['target'] as String;
        final pu = pos[u];
        final pv = pos[v];
        if (pu == null || pv == null) continue;
        final delta = pv - pu;
        final dist = delta.distance;
        if (dist > 95) {
          final pull = delta * 0.04;
          pos[u] = pu + pull;
          pos[v] = pv - pull;
        }
      }
    }
    return pos;
  }

  void _handleCanvasTap(TapUpDetails details) {
    final scenePoint = _transformCtrl.toScene(details.localPosition);
    String? hitId;
    double bestDist = 28.0;
    for (final entry in _positions.entries) {
      final d = (entry.value - scenePoint).distance;
      if (d < bestDist) {
        bestDist = d;
        hitId = entry.key;
      }
    }
    setState(() => _selectedNodeId = hitId);
  }

  @override
  Widget build(BuildContext context) {
    final selectedNode = _selectedNodeId == null
        ? null
        : _nodes.where((n) => n['account_id'] == _selectedNodeId).firstOrNull;

    final incomingEdges = _selectedNodeId == null
        ? <Map<String, dynamic>>[]
        : _edges.where((e) => e['target'] == _selectedNodeId).toList();
    final outgoingEdges = _selectedNodeId == null
        ? <Map<String, dynamic>>[]
        : _edges.where((e) => e['source'] == _selectedNodeId).toList();

    return Scaffold(
      appBar: AppBar(
        title: const Text('Mule Network Explorer'),
        actions: [
          IconButton(
            tooltip: 'Reset zoom',
            icon: const Icon(Icons.center_focus_strong_outlined),
            onPressed: () => _transformCtrl.value = Matrix4.identity(),
          ),
          IconButton(icon: const Icon(Icons.refresh), onPressed: _loadGraph),
        ],
      ),
      body: Column(
        children: [
          _buildFilterBar(),
          Expanded(
            child: _loading
                ? const Center(child: CircularProgressIndicator())
                : _error != null
                    ? AsyncErrorView(message: _error!, onRetry: _loadGraph)
                    : _nodes.isEmpty
                        ? const EmptyStateView(
                            icon: Icons.hub_outlined,
                            title: 'No graph nodes match filters',
                            subtitle: 'Lower the minimum amount or disable suspicious-only filter.',
                          )
                        : Stack(
                            children: [
                              Container(
                                color: AppColors.obsidian,
                                child: InteractiveViewer(
                                  transformationController: _transformCtrl,
                                  constrained: false,
                                  boundaryMargin: const EdgeInsets.all(180),
                                  minScale: 0.35,
                                  maxScale: 3.0,
                                  child: GestureDetector(
                                    onTapUp: _handleCanvasTap,
                                    child: CustomPaint(
                                      size: const Size(_canvasSize, _canvasSize),
                                      painter: _TransactionGraphPainter(
                                        nodes: _nodes,
                                        edges: _edges,
                                        positions: _positions,
                                        selectedNodeId: _selectedNodeId,
                                        highlightedRingId: _selectedRingId,
                                      ),
                                    ),
                                  ),
                                ),
                              ),
                              Positioned(
                                top: 10,
                                left: 10,
                                child: _buildLegendOverlay(),
                              ),
                              if (selectedNode != null)
                                Positioned(
                                  left: 12,
                                  right: 12,
                                  bottom: 12,
                                  child: _buildSelectedNodePanel(
                                    selectedNode,
                                    incomingEdges,
                                    outgoingEdges,
                                  ),
                                ),
                            ],
                          ),
          ),
        ],
      ),
    );
  }

  Widget _buildFilterBar() {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
      decoration: const BoxDecoration(
        color: AppColors.midnight,
        border: Border(bottom: BorderSide(color: AppColors.border)),
      ),
      child: SingleChildScrollView(
        scrollDirection: Axis.horizontal,
        child: Row(
          children: [
            FilterChip(
              label: const Text('Suspicious Only'),
              selected: _onlySuspicious,
              onSelected: (v) {
                setState(() => _onlySuspicious = v);
                _loadGraph();
              },
            ),
            const SizedBox(width: 8),
            PopupMenuButton<double>(
              onSelected: (val) {
                setState(() => _minAmount = val);
                _loadGraph();
              },
              itemBuilder: (_) => const [
                PopupMenuItem(value: 0, child: Text('All Amounts')),
                PopupMenuItem(value: 5000, child: Text('>= ₹5,000')),
                PopupMenuItem(value: 15000, child: Text('>= ₹15,000')),
                PopupMenuItem(value: 30000, child: Text('>= ₹30,000')),
              ],
              child: Chip(
                avatar: const Icon(Icons.filter_alt_outlined, size: 15, color: AppColors.iceBlue),
                label: Text(_minAmount > 0 ? '>= ${Formatters.inr(_minAmount)}' : 'Amount: All'),
              ),
            ),
            const SizedBox(width: 8),
            if (_rings.isNotEmpty)
              PopupMenuButton<String?>(
                onSelected: (val) => setState(() => _selectedRingId = val),
                itemBuilder: (_) => [
                  const PopupMenuItem<String?>(value: null, child: Text('Highlight: None')),
                  ..._rings.map(
                    (r) => PopupMenuItem<String?>(
                      value: r['ring_id'] as String,
                      child: Text('${r['ring_id']} (${r['account_count']} accs)'),
                    ),
                  ),
                ],
                child: Chip(
                  avatar: const Icon(Icons.workspaces_outline, size: 15, color: AppColors.riskHigh),
                  label: Text(_selectedRingId ?? 'Mule Rings (${_rings.length})'),
                ),
              ),
          ],
        ),
      ),
    );
  }

  Widget _buildLegendOverlay() {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
      decoration: BoxDecoration(
        color: AppColors.midnight.withValues(alpha: 0.90),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: AppColors.border),
      ),
      child: const Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _GraphLegendRow(color: AppColors.riskCritical, label: 'Critical / High Risk'),
          SizedBox(height: 3),
          _GraphLegendRow(color: AppColors.riskMedium, label: 'Medium Risk'),
          SizedBox(height: 3),
          _GraphLegendRow(color: AppColors.electricBlue, label: 'Normal Account'),
          SizedBox(height: 3),
          Text('Arrow: Money flow · Width: Amount', style: TextStyle(fontSize: 10, color: AppColors.textMuted)),
        ],
      ),
    );
  }

  Widget _buildSelectedNodePanel(
    Map<String, dynamic> node,
    List<Map<String, dynamic>> incoming,
    List<Map<String, dynamic>> outgoing,
  ) {
    final accId = node['account_id'] as String;
    final totalIn = incoming.fold<double>(0, (s, e) => s + (e['total_amount'] as num).toDouble());
    final totalOut = outgoing.fold<double>(0, (s, e) => s + (e['total_amount'] as num).toDouble());

    return SectionCard(
      borderColor: AppColors.electricBlue,
      padding: const EdgeInsets.all(14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Text(accId, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w700)),
                        const SizedBox(width: 8),
                        RiskBadge(
                          category: node['risk_category'] as String,
                          score: node['risk_score'] as int,
                        ),
                      ],
                    ),
                    const SizedBox(height: 2),
                    Text(
                      '${node['holder_name']} · ${node['upi_handle']}',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(fontSize: 11.5, color: AppColors.textSecondary),
                    ),
                  ],
                ),
              ),
              IconButton(
                icon: const Icon(Icons.close, size: 18),
                onPressed: () => setState(() => _selectedNodeId = null),
              ),
            ],
          ),
          const SizedBox(height: 8),
          Text(
            'In: ${incoming.length} links (${Formatters.inr(totalIn)})  ·  Out: ${outgoing.length} links (${Formatters.inr(totalOut)})',
            style: const TextStyle(fontSize: 12, color: AppColors.iceBlue),
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(
                child: OutlinedButton(
                  onPressed: () => context.push('/tracing?accountId=$accId'),
                  style: OutlinedButton.styleFrom(
                    foregroundColor: AppColors.iceBlue,
                    side: const BorderSide(color: AppColors.border),
                  ),
                  child: const Text('Trace Flow', style: TextStyle(fontSize: 12.5)),
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: ElevatedButton(
                  onPressed: () => context.push('/account/$accId'),
                  child: const Text('Investigate', style: TextStyle(fontSize: 12.5)),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

class _GraphLegendRow extends StatelessWidget {
  final Color color;
  final String label;
  const _GraphLegendRow({required this.color, required this.label});

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Container(width: 9, height: 9, decoration: BoxDecoration(color: color, shape: BoxShape.circle)),
        const SizedBox(width: 6),
        Text(label, style: const TextStyle(fontSize: 10.5, color: AppColors.textSecondary)),
      ],
    );
  }
}

class _TransactionGraphPainter extends CustomPainter {
  final List<Map<String, dynamic>> nodes;
  final List<Map<String, dynamic>> edges;
  final Map<String, Offset> positions;
  final String? selectedNodeId;
  final String? highlightedRingId;

  _TransactionGraphPainter({
    required this.nodes,
    required this.edges,
    required this.positions,
    required this.selectedNodeId,
    required this.highlightedRingId,
  });

  @override
  void paint(Canvas canvas, Size size) {
    // Subtle dark blueprint grid
    final gridPaint = Paint()
      ..color = AppColors.border.withValues(alpha: 0.25)
      ..strokeWidth = 0.7;
    for (double x = 0; x <= size.width; x += 60) {
      canvas.drawLine(Offset(x, 0), Offset(x, size.height), gridPaint);
    }
    for (double y = 0; y <= size.height; y += 60) {
      canvas.drawLine(Offset(0, y), Offset(size.width, y), gridPaint);
    }

    // Draw directed edges
    for (final edge in edges) {
      final src = edge['source'] as String;
      final dst = edge['target'] as String;
      final p1 = positions[src];
      final p2 = positions[dst];
      if (p1 == null || p2 == null) continue;

      final amt = (edge['total_amount'] as num).toDouble();
      final isSusp = (edge['is_suspicious_link'] as bool?) ?? false;
      final touchesSelected = selectedNodeId != null && (src == selectedNodeId || dst == selectedNodeId);

      final width = (1.1 + math.log(math.max(1.0, amt)) * 0.25).clamp(1.2, 4.5);
      final color = touchesSelected
          ? AppColors.iceBlue
          : isSusp
              ? AppColors.riskHigh.withValues(alpha: 0.75)
              : AppColors.border.withValues(alpha: 0.75);

      final paint = Paint()
        ..color = color
        ..strokeWidth = touchesSelected ? width + 0.8 : width
        ..style = PaintingStyle.stroke;

      final vec = p2 - p1;
      final len = vec.distance;
      if (len < 1) continue;
      final dir = vec / len;
      final start = p1 + dir * 15;
      final end = p2 - dir * 18;
      canvas.drawLine(start, end, paint);

      // Arrowhead
      const arrowLen = 7.0;
      const arrowAngle = 0.45;
      final back = -dir;
      final leftWing = Offset(
        back.dx * math.cos(arrowAngle) - back.dy * math.sin(arrowAngle),
        back.dx * math.sin(arrowAngle) + back.dy * math.cos(arrowAngle),
      );
      final rightWing = Offset(
        back.dx * math.cos(-arrowAngle) - back.dy * math.sin(-arrowAngle),
        back.dx * math.sin(-arrowAngle) + back.dy * math.cos(-arrowAngle),
      );
      final arrowPath = Path()
        ..moveTo(end.dx, end.dy)
        ..lineTo(end.dx + leftWing.dx * arrowLen, end.dy + leftWing.dy * arrowLen)
        ..lineTo(end.dx + rightWing.dx * arrowLen, end.dy + rightWing.dy * arrowLen)
        ..close();
      canvas.drawPath(arrowPath, Paint()..color = color..style = PaintingStyle.fill);
    }

    // Draw account nodes
    for (final node in nodes) {
      final id = node['account_id'] as String;
      final center = positions[id];
      if (center == null) continue;

      final score = (node['risk_score'] as int?) ?? 0;
      final isSusp = (node['is_suspicious'] as bool?) ?? false;
      final isSelected = id == selectedNodeId;
      final inHighlightedRing = highlightedRingId != null && node['ring_id'] == highlightedRingId;

      final fillColor = isSusp ? AppColors.forRiskScore(score) : AppColors.surfaceElevated;
      final radius = isSelected ? 17.0 : (isSusp ? 14.5 : 11.5);

      if (isSelected || inHighlightedRing) {
        canvas.drawCircle(
          center,
          radius + 5,
          Paint()
            ..color = (isSelected ? AppColors.iceBlue : AppColors.riskCritical).withValues(alpha: 0.35)
            ..style = PaintingStyle.fill,
        );
      }

      canvas.drawCircle(center, radius, Paint()..color = fillColor);
      canvas.drawCircle(
        center,
        radius,
        Paint()
          ..color = isSelected ? AppColors.textPrimary : (isSusp ? Colors.white : AppColors.textPrimary)
          ..strokeWidth = isSelected ? 2.4 : 1.3
          ..style = PaintingStyle.stroke,
      );

      if (isSusp || isSelected || inHighlightedRing) {
        final tp = TextPainter(
          text: TextSpan(
            text: id,
            style: const TextStyle(color: AppColors.textPrimary, fontSize: 9.5, fontWeight: FontWeight.w600),
          ),
          textDirection: TextDirection.ltr,
        )..layout();
        tp.paint(canvas, Offset(center.dx - tp.width / 2, center.dy + radius + 3));
      }
    }
  }

  @override
  bool shouldRepaint(covariant _TransactionGraphPainter oldDelegate) => true;
}
