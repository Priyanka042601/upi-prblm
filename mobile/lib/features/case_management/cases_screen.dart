import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:muleshield_ai/config/app_theme.dart';
import 'package:muleshield_ai/core/formatters.dart';
import 'package:muleshield_ai/providers/app_providers.dart';
import 'package:muleshield_ai/shared/widgets.dart';

class CasesScreen extends ConsumerStatefulWidget {
  const CasesScreen({super.key});

  @override
  ConsumerState<CasesScreen> createState() => _CasesScreenState();
}

class _CasesScreenState extends ConsumerState<CasesScreen> with SingleTickerProviderStateMixin {
  late TabController _tabCtrl;
  String _statusFilter = 'All';
  bool _loading = true;
  String? _error;
  List<Map<String, dynamic>> _cases = [];
  List<Map<String, dynamic>> _auditLogs = [];

  @override
  void initState() {
    super.initState();
    _tabCtrl = TabController(length: 2, vsync: this);
    _loadData();
  }

  @override
  void dispose() {
    _tabCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadData() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final api = ref.read(apiClientProvider);
      final casesRes = await api.getCases(status: _statusFilter == 'All' ? null : _statusFilter);
      final auditRes = await api.getAuditLogs();
      if (mounted) {
        setState(() {
          _cases = List<Map<String, dynamic>>.from(casesRes['items'] as List);
          _auditLogs = List<Map<String, dynamic>>.from(auditRes['items'] as List);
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

  Future<void> _openCreateCaseModal() async {
    final titleCtrl = TextEditingController();
    final accCtrl = TextEditingController();
    final summaryCtrl = TextEditingController();
    String priority = 'High';

    final created = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setModalState) => AlertDialog(
          backgroundColor: AppColors.surface,
          title: const Text('New Investigation Case'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextField(controller: titleCtrl, decoration: const InputDecoration(labelText: 'Case Title')),
                const SizedBox(height: 10),
                TextField(
                  controller: accCtrl,
                  decoration: const InputDecoration(labelText: 'Primary Account ID (e.g., ACC-1250)'),
                ),
                const SizedBox(height: 10),
                DropdownButtonFormField<String>(
                  initialValue: priority,
                  decoration: const InputDecoration(labelText: 'Priority'),
                  items: ['Low', 'Medium', 'High', 'Critical']
                      .map((p) => DropdownMenuItem(value: p, child: Text(p)))
                      .toList(),
                  onChanged: (v) => setModalState(() => priority = v ?? 'High'),
                ),
                const SizedBox(height: 10),
                TextField(controller: summaryCtrl, maxLines: 2, decoration: const InputDecoration(labelText: 'Summary')),
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
            ElevatedButton(
              onPressed: () async {
                if (titleCtrl.text.trim().isEmpty || accCtrl.text.trim().isEmpty) return;
                try {
                  await ref.read(apiClientProvider).createCase(
                        title: titleCtrl.text.trim(),
                        primaryAccountId: accCtrl.text.trim(),
                        priority: priority,
                        summary: summaryCtrl.text.trim(),
                      );
                  if (ctx.mounted) Navigator.pop(ctx, true);
                } catch (e) {
                  if (ctx.mounted) {
                    ScaffoldMessenger.of(ctx).showSnackBar(SnackBar(content: Text(e.toString())));
                  }
                }
              },
              child: const Text('Create'),
            ),
          ],
        ),
      ),
    );
    if (created == true) _loadData();
  }

  Future<void> _openCaseDetailSheet(Map<String, dynamic> caseData) async {
    final noteCtrl = TextEditingController();
    String currentStatus = caseData['status'] as String;
    int? assignedId = caseData['assigned_investigator_id'] as int?;
    final investigators = await ref.read(investigatorsProvider.future);
    if (!mounted) return;

    await showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.surface,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(18))),
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setSheetState) {
          final notes = List<Map<String, dynamic>>.from(caseData['notes'] as List? ?? []);
          final relatedAccs = List<String>.from(caseData['related_accounts'] as List? ?? []);
          return DraggableScrollableSheet(
            expand: false,
            initialChildSize: 0.78,
            maxChildSize: 0.94,
            builder: (_, scrollCtrl) => ListView(
              controller: scrollCtrl,
              padding: EdgeInsets.fromLTRB(18, 18, 18, MediaQuery.of(ctx).viewInsets.bottom + 24),
              children: [
                Text(caseData['case_number'] as String,
                    style: const TextStyle(fontSize: 12, color: AppColors.iceBlue, fontWeight: FontWeight.w600)),
                const SizedBox(height: 4),
                Text(caseData['title'] as String, style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700)),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: DropdownButtonFormField<String>(
                        initialValue: currentStatus,
                        decoration: const InputDecoration(labelText: 'Case Status'),
                        items: ['Open', 'Under Investigation', 'Escalated', 'Closed']
                            .map((s) => DropdownMenuItem(value: s, child: Text(s)))
                            .toList(),
                        onChanged: (v) async {
                          if (v == null) return;
                          final updated = await ref.read(apiClientProvider).updateCase(caseData['id'] as int, status: v);
                          setSheetState(() {
                            currentStatus = v;
                            caseData = updated;
                          });
                          _loadData();
                        },
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: DropdownButtonFormField<int?>(
                        initialValue: assignedId,
                        decoration: const InputDecoration(labelText: 'Investigator'),
                        items: investigators
                            .map((u) => DropdownMenuItem<int?>(
                                  value: u['id'] as int,
                                  child: Text(u['full_name'] as String, overflow: TextOverflow.ellipsis),
                                ))
                            .toList(),
                        onChanged: (v) async {
                          if (v == null) return;
                          final updated = await ref
                              .read(apiClientProvider)
                              .updateCase(caseData['id'] as int, assignedInvestigatorId: v);
                          setSheetState(() {
                            assignedId = v;
                            caseData = updated;
                          });
                          _loadData();
                        },
                      ),
                    ),
                  ],
                ),
                if (caseData['summary'] != null && (caseData['summary'] as String).isNotEmpty) ...[
                  const SizedBox(height: 12),
                  Text(caseData['summary'] as String,
                      style: const TextStyle(fontSize: 12.5, color: AppColors.textSecondary)),
                ],
                const SizedBox(height: 12),
                const Text('Related Accounts', style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600)),
                const SizedBox(height: 6),
                Wrap(
                  spacing: 8,
                  children: relatedAccs
                      .map(
                        (aid) => ActionChip(
                          label: Text(aid),
                          onPressed: () {
                            Navigator.pop(ctx);
                            context.push('/account/$aid');
                          },
                        ),
                      )
                      .toList(),
                ),
                const SizedBox(height: 16),
                const Text('Investigation Notes', style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600)),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(
                      child: TextField(
                        controller: noteCtrl,
                        decoration: const InputDecoration(hintText: 'Add investigation note...'),
                      ),
                    ),
                    const SizedBox(width: 8),
                    ElevatedButton(
                      onPressed: () async {
                        if (noteCtrl.text.trim().isEmpty) return;
                        final updated = await ref
                            .read(apiClientProvider)
                            .addCaseNote(caseData['id'] as int, noteCtrl.text.trim());
                        noteCtrl.clear();
                        setSheetState(() => caseData = updated);
                        _loadData();
                      },
                      child: const Text('Add'),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                ...notes.map(
                  (n) => Container(
                    margin: const EdgeInsets.only(bottom: 8),
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(
                      color: AppColors.midnight,
                      borderRadius: BorderRadius.circular(10),
                      border: Border.all(color: AppColors.border),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            Text(n['author_name'] as String,
                                style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: AppColors.iceBlue)),
                            Text(Formatters.shortTimestamp(n['created_at'] as String),
                                style: const TextStyle(fontSize: 10.5, color: AppColors.textMuted)),
                          ],
                        ),
                        const SizedBox(height: 4),
                        Text(n['note_text'] as String, style: const TextStyle(fontSize: 12.5)),
                      ],
                    ),
                  ),
                ),
              ],
            ),
          );
        },
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Case Management'),
        bottom: TabBar(
          controller: _tabCtrl,
          indicatorColor: AppColors.electricBlue,
          tabs: const [
            Tab(text: 'Cases'),
            Tab(text: 'Audit Trail'),
          ],
        ),
        actions: [
          IconButton(icon: const Icon(Icons.refresh), onPressed: _loadData),
        ],
      ),
      floatingActionButton: FloatingActionButton.extended(
        backgroundColor: AppColors.cobalt,
        foregroundColor: Colors.white,
        onPressed: _openCreateCaseModal,
        icon: const Icon(Icons.add),
        label: const Text('New Case'),
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? AsyncErrorView(message: _error!, onRetry: _loadData)
              : TabBarView(
                  controller: _tabCtrl,
                  children: [
                    _buildCasesTab(),
                    _buildAuditTab(),
                  ],
                ),
    );
  }

  Widget _buildCasesTab() {
    return Column(
      children: [
        SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
          child: Row(
            children: ['All', 'Open', 'Under Investigation', 'Escalated', 'Closed'].map((st) {
              return Padding(
                padding: const EdgeInsets.only(right: 8),
                child: FilterChip(
                  label: Text(st),
                  selected: _statusFilter == st,
                  onSelected: (_) {
                    setState(() => _statusFilter = st);
                    _loadData();
                  },
                ),
              );
            }).toList(),
          ),
        ),
        Expanded(
          child: _cases.isEmpty
              ? const EmptyStateView(
                  icon: Icons.folder_off_outlined,
                  title: 'No cases in this status',
                  subtitle: 'Open a case from an alert or tap New Case.',
                )
              : ListView.separated(
                  padding: const EdgeInsets.fromLTRB(16, 4, 16, 84),
                  itemCount: _cases.length,
                  separatorBuilder: (_, __) => const SizedBox(height: 10),
                  itemBuilder: (_, idx) {
                    final c = _cases[idx];
                    return SectionCard(
                      onTap: () => _openCaseDetailSheet(c),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            children: [
                              Text(c['case_number'] as String,
                                  style: const TextStyle(fontSize: 12, color: AppColors.iceBlue, fontWeight: FontWeight.w600)),
                              const Spacer(),
                              StatusPill(label: c['status'] as String),
                            ],
                          ),
                          const SizedBox(height: 6),
                          Text(c['title'] as String, style: const TextStyle(fontSize: 14.5, fontWeight: FontWeight.w600)),
                          const SizedBox(height: 4),
                          Text(
                            'Primary: ${c['primary_account_id']} · Priority: ${c['priority']} · Notes: ${(c['notes'] as List).length}',
                            style: const TextStyle(fontSize: 12, color: AppColors.textSecondary),
                          ),
                          if (c['assigned_investigator_name'] != null)
                            Padding(
                              padding: const EdgeInsets.only(top: 4),
                              child: Text(
                                'Assignee: ${c['assigned_investigator_name']}',
                                style: const TextStyle(fontSize: 11.5, color: AppColors.textMuted),
                              ),
                            ),
                        ],
                      ),
                    );
                  },
                ),
        ),
      ],
    );
  }

  Widget _buildAuditTab() {
    if (_auditLogs.isEmpty) {
      return const EmptyStateView(
        icon: Icons.history,
        title: 'No audit records yet',
        subtitle: 'Investigator actions are recorded automatically.',
      );
    }
    return ListView.separated(
      padding: const EdgeInsets.all(16),
      itemCount: _auditLogs.length,
      separatorBuilder: (_, __) => const SizedBox(height: 8),
      itemBuilder: (_, idx) {
        final l = _auditLogs[idx];
        return SectionCard(
          padding: const EdgeInsets.all(12),
          child: Row(
            children: [
              const Icon(Icons.verified_outlined, size: 18, color: AppColors.iceBlue),
              const SizedBox(width: 10),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('${l['action']} · ${l['entity_id']}',
                        style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600)),
                    Text('${l['actor_email']} · ${Formatters.shortTimestamp(l['created_at'] as String)}',
                        style: const TextStyle(fontSize: 11.5, color: AppColors.textSecondary)),
                  ],
                ),
              ),
            ],
          ),
        );
      },
    );
  }
}
