import 'package:dio/dio.dart';
import 'package:muleshield_ai/config/app_config.dart';
import 'package:muleshield_ai/services/token_storage.dart';

class ApiException implements Exception {
  final String message;
  final int? statusCode;

  ApiException(this.message, {this.statusCode});

  @override
  String toString() => message;
}

class ApiClient {
  final Dio _dio;
  final TokenStorage _tokenStorage;

  ApiClient({TokenStorage? tokenStorage, Dio? dio})
      : _tokenStorage = tokenStorage ?? TokenStorage(),
        _dio = dio ??
            Dio(
              BaseOptions(
                baseUrl: AppConfig.baseUrl,
                connectTimeout: const Duration(seconds: 12),
                receiveTimeout: const Duration(seconds: 25),
                headers: {'Content-Type': 'application/json'},
              ),
            ) {
    _dio.interceptors.add(
      InterceptorsWrapper(
        onRequest: (options, handler) async {
          final token = await _tokenStorage.readToken();
          if (token != null && token.isNotEmpty) {
            options.headers['Authorization'] = 'Bearer $token';
          }
          handler.next(options);
        },
      ),
    );
  }

  T _unwrap<T>(Response response) {
    return response.data as T;
  }

  Never _rethrow(Object e) {
    if (e is DioException) {
      final data = e.response?.data;
      if (data is Map && data['detail'] != null) {
        throw ApiException(data['detail'].toString(), statusCode: e.response?.statusCode);
      }
      if (e.type == DioExceptionType.connectionTimeout ||
          e.type == DioExceptionType.connectionError) {
        throw ApiException(
          'Cannot reach backend at ${AppConfig.baseUrl}. Ensure FastAPI server is running.',
        );
      }
      throw ApiException(e.message ?? 'Network request failed', statusCode: e.response?.statusCode);
    }
    throw ApiException(e.toString());
  }

  // --- Auth ---
  Future<Map<String, dynamic>> login(String email, String password) async {
    try {
      final res = await _dio.post('/api/auth/login', data: {'email': email, 'password': password});
      return _unwrap<Map<String, dynamic>>(res);
    } catch (e) {
      _rethrow(e);
    }
  }

  Future<Map<String, dynamic>> getMe() async {
    try {
      final res = await _dio.get('/api/auth/me');
      return _unwrap<Map<String, dynamic>>(res);
    } catch (e) {
      _rethrow(e);
    }
  }

  Future<Map<String, dynamic>> updatePreferences({bool? notificationsEnabled, String? fcmToken}) async {
    try {
      final res = await _dio.patch(
        '/api/auth/preferences',
        data: {
          if (notificationsEnabled != null) 'notifications_enabled': notificationsEnabled,
          if (fcmToken != null) 'fcm_token': fcmToken,
        },
      );
      return _unwrap<Map<String, dynamic>>(res);
    } catch (e) {
      _rethrow(e);
    }
  }

  // --- Dashboard ---
  Future<Map<String, dynamic>> getDashboardSummary() async {
    try {
      final res = await _dio.get('/api/dashboard/summary');
      return _unwrap<Map<String, dynamic>>(res);
    } catch (e) {
      _rethrow(e);
    }
  }

  Future<Map<String, dynamic>> getFraudTrends() async {
    try {
      final res = await _dio.get('/api/dashboard/fraud-trends');
      return _unwrap<Map<String, dynamic>>(res);
    } catch (e) {
      _rethrow(e);
    }
  }

  Future<Map<String, dynamic>> getModelMetrics() async {
    try {
      final res = await _dio.get('/api/dashboard/model-metrics');
      return _unwrap<Map<String, dynamic>>(res);
    } catch (e) {
      _rethrow(e);
    }
  }

  // --- Alerts ---
  Future<Map<String, dynamic>> getAlerts({
    String? riskCategory,
    String? status,
    String sortBy = 'date_desc',
  }) async {
    try {
      final res = await _dio.get(
        '/api/fraud/alerts',
        queryParameters: {
          if (riskCategory != null && riskCategory.isNotEmpty) 'risk_category': riskCategory,
          if (status != null && status.isNotEmpty) 'status': status,
          'sort_by': sortBy,
          'limit': 100,
        },
      );
      return _unwrap<Map<String, dynamic>>(res);
    } catch (e) {
      _rethrow(e);
    }
  }

  Future<Map<String, dynamic>> updateAlert(int alertId, {String? status, int? assignedToUserId}) async {
    try {
      final res = await _dio.patch(
        '/api/fraud/alerts/$alertId',
        data: {
          if (status != null) 'status': status,
          if (assignedToUserId != null) 'assigned_to_user_id': assignedToUserId,
        },
      );
      return _unwrap<Map<String, dynamic>>(res);
    } catch (e) {
      _rethrow(e);
    }
  }

  Future<Map<String, dynamic>> runAnalysis() async {
    try {
      final res = await _dio.post('/api/fraud/analyze');
      return _unwrap<Map<String, dynamic>>(res);
    } catch (e) {
      _rethrow(e);
    }
  }

  // --- Graph & Mule Rings ---
  Future<Map<String, dynamic>> getNetworkGraph({
    double? minAmount,
    bool onlySuspicious = false,
    int maxNodes = 70,
    String? startDate,
    String? endDate,
  }) async {
    try {
      final res = await _dio.get(
        '/api/graph/network',
        queryParameters: {
          if (minAmount != null && minAmount > 0) 'min_amount': minAmount,
          if (startDate != null) 'start_date': startDate,
          if (endDate != null) 'end_date': endDate,
          'only_suspicious': onlySuspicious,
          'max_nodes': maxNodes,
        },
      );
      return _unwrap<Map<String, dynamic>>(res);
    } catch (e) {
      _rethrow(e);
    }
  }

  Future<Map<String, dynamic>> getMuleRings() async {
    try {
      final res = await _dio.get('/api/graph/mule-rings');
      return _unwrap<Map<String, dynamic>>(res);
    } catch (e) {
      _rethrow(e);
    }
  }

  // --- Accounts & Money Tracing ---
  Future<Map<String, dynamic>> getAccounts({String? search, String? riskCategory}) async {
    try {
      final res = await _dio.get(
        '/api/accounts',
        queryParameters: {
          if (search != null && search.isNotEmpty) 'search': search,
          if (riskCategory != null && riskCategory.isNotEmpty) 'risk_category': riskCategory,
          'limit': 80,
        },
      );
      return _unwrap<Map<String, dynamic>>(res);
    } catch (e) {
      _rethrow(e);
    }
  }

  Future<Map<String, dynamic>> getAccountDetail(String accountId) async {
    try {
      final res = await _dio.get('/api/accounts/$accountId');
      return _unwrap<Map<String, dynamic>>(res);
    } catch (e) {
      _rethrow(e);
    }
  }

  Future<Map<String, dynamic>> getAccountTransactions(String accountId, {String? direction}) async {
    try {
      final res = await _dio.get(
        '/api/accounts/$accountId/transactions',
        queryParameters: {if (direction != null) 'direction': direction},
      );
      return _unwrap<Map<String, dynamic>>(res);
    } catch (e) {
      _rethrow(e);
    }
  }

  Future<Map<String, dynamic>> getAccountConnections(String accountId) async {
    try {
      final res = await _dio.get('/api/accounts/$accountId/connections');
      return _unwrap<Map<String, dynamic>>(res);
    } catch (e) {
      _rethrow(e);
    }
  }

  Future<Map<String, dynamic>> traceMoneyFlow(
    String accountId, {
    double? minAmount,
    int maxHops = 3,
    String? startDate,
    String? endDate,
  }) async {
    try {
      final res = await _dio.get(
        '/api/tracing/$accountId',
        queryParameters: {
          if (minAmount != null && minAmount > 0) 'min_amount': minAmount,
          if (startDate != null) 'start_date': startDate,
          if (endDate != null) 'end_date': endDate,
          'max_hops': maxHops,
        },
      );
      return _unwrap<Map<String, dynamic>>(res);
    } catch (e) {
      _rethrow(e);
    }
  }

  // --- Cases & Audit ---
  Future<Map<String, dynamic>> getCases({String? status}) async {
    try {
      final res = await _dio.get(
        '/api/cases',
        queryParameters: {if (status != null && status.isNotEmpty) 'status': status},
      );
      return _unwrap<Map<String, dynamic>>(res);
    } catch (e) {
      _rethrow(e);
    }
  }

  Future<Map<String, dynamic>> getInvestigators() async {
    try {
      final res = await _dio.get('/api/cases/users/investigators');
      return _unwrap<Map<String, dynamic>>(res);
    } catch (e) {
      _rethrow(e);
    }
  }

  Future<Map<String, dynamic>> createCase({
    required String title,
    required String primaryAccountId,
    String? ringId,
    String priority = 'High',
    int? assignedInvestigatorId,
    String? summary,
    List<String> relatedAccounts = const [],
  }) async {
    try {
      final res = await _dio.post(
        '/api/cases',
        data: {
          'title': title,
          'primary_account_id': primaryAccountId,
          if (ringId != null) 'ring_id': ringId,
          'priority': priority,
          if (assignedInvestigatorId != null) 'assigned_investigator_id': assignedInvestigatorId,
          if (summary != null) 'summary': summary,
          'related_accounts': relatedAccounts,
        },
      );
      return _unwrap<Map<String, dynamic>>(res);
    } catch (e) {
      _rethrow(e);
    }
  }

  Future<Map<String, dynamic>> updateCase(
    int caseId, {
    String? status,
    String? priority,
    int? assignedInvestigatorId,
  }) async {
    try {
      final res = await _dio.patch(
        '/api/cases/$caseId',
        data: {
          if (status != null) 'status': status,
          if (priority != null) 'priority': priority,
          if (assignedInvestigatorId != null) 'assigned_investigator_id': assignedInvestigatorId,
        },
      );
      return _unwrap<Map<String, dynamic>>(res);
    } catch (e) {
      _rethrow(e);
    }
  }

  Future<Map<String, dynamic>> addCaseNote(int caseId, String noteText) async {
    try {
      final res = await _dio.post('/api/cases/$caseId/notes', data: {'note_text': noteText});
      return _unwrap<Map<String, dynamic>>(res);
    } catch (e) {
      _rethrow(e);
    }
  }

  Future<Map<String, dynamic>> getAuditLogs() async {
    try {
      final res = await _dio.get('/api/audit-logs');
      return _unwrap<Map<String, dynamic>>(res);
    } catch (e) {
      _rethrow(e);
    }
  }

  // --- Notifications & Realtime Simulation ---
  Future<Map<String, dynamic>> getNotifications() async {
    try {
      final res = await _dio.get('/api/notifications');
      return _unwrap<Map<String, dynamic>>(res);
    } catch (e) {
      _rethrow(e);
    }
  }

  Future<void> markNotificationRead(int id) async {
    try {
      await _dio.patch('/api/notifications/$id/read');
    } catch (e) {
      _rethrow(e);
    }
  }

  Future<Map<String, dynamic>> getSimulationStatus() async {
    try {
      final res = await _dio.get('/api/simulation/status');
      return _unwrap<Map<String, dynamic>>(res);
    } catch (e) {
      _rethrow(e);
    }
  }

  Future<Map<String, dynamic>> startSimulation({int seed = 101}) async {
    try {
      final res = await _dio.post('/api/simulation/start', queryParameters: {'seed': seed});
      return _unwrap<Map<String, dynamic>>(res);
    } catch (e) {
      _rethrow(e);
    }
  }

  Future<Map<String, dynamic>> stopSimulation() async {
    try {
      final res = await _dio.post('/api/simulation/stop');
      return _unwrap<Map<String, dynamic>>(res);
    } catch (e) {
      _rethrow(e);
    }
  }

  Future<Map<String, dynamic>> stepSimulation() async {
    try {
      final res = await _dio.post('/api/simulation/step');
      return _unwrap<Map<String, dynamic>>(res);
    } catch (e) {
      _rethrow(e);
    }
  }
}
