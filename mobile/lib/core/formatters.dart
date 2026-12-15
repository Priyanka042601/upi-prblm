import 'package:intl/intl.dart';

class Formatters {
  static final NumberFormat _inr = NumberFormat.currency(
    locale: 'en_IN',
    symbol: '₹',
    decimalDigits: 0,
  );

  static final NumberFormat _inrExact = NumberFormat.currency(
    locale: 'en_IN',
    symbol: '₹',
    decimalDigits: 2,
  );

  static String inr(num value, {bool exact = false}) {
    return exact ? _inrExact.format(value) : _inr.format(value);
  }

  static String compactNumber(num value) {
    return NumberFormat.compact(locale: 'en_IN').format(value);
  }

  static String shortTimestamp(String iso) {
    try {
      final dt = DateTime.parse(iso).toLocal();
      return DateFormat('dd MMM, HH:mm').format(dt);
    } catch (_) {
      return iso;
    }
  }

  static String fullTimestamp(String iso) {
    try {
      final dt = DateTime.parse(iso).toLocal();
      return DateFormat('dd MMM yyyy, HH:mm:ss').format(dt);
    } catch (_) {
      return iso;
    }
  }
}
