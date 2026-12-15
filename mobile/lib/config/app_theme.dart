import 'package:flutter/material.dart';

class AppColors {
  // Crisp White & Black Financial Operations Palette
  static const Color obsidian = Color(0xFFF6F7F9); // Page background (soft off-white)
  static const Color midnight = Color(0xFFFFFFFF); // Header, nav bar, inputs (pure white)
  static const Color surface = Color(0xFFFFFFFF); // Cards
  static const Color surfaceElevated = Color(0xFFF1F3F6);
  static const Color border = Color(0xFFE2E5EA);

  static const Color cobalt = Color(0xFF111111); // Primary black CTA / accent
  static const Color electricBlue = Color(0xFF18181B); // Charcoal black ink / chart primary
  static const Color iceBlue = Color(0xFF111111); // High-contrast black highlight
  static const Color deepBlueWash = Color(0xFFEEEFF2); // Subtle neutral banner fill

  static const Color textPrimary = Color(0xFF0A0A0A);
  static const Color textSecondary = Color(0xFF52525B);
  static const Color textMuted = Color(0xFF71717A);

  // Restrained Risk Indicators
  static const Color riskCritical = Color(0xFFDC2626);
  static const Color riskHigh = Color(0xFFEA580C);
  static const Color riskMedium = Color(0xFFD97706);
  static const Color riskLow = Color(0xFF3F3F46);
  static const Color safeGreen = Color(0xFF15803D);

  static Color forRiskCategory(String category) {
    switch (category.toLowerCase()) {
      case 'critical':
        return riskCritical;
      case 'high':
        return riskHigh;
      case 'medium':
        return riskMedium;
      default:
        return riskLow;
    }
  }

  static Color forRiskScore(int score) {
    if (score >= 85) return riskCritical;
    if (score >= 65) return riskHigh;
    if (score >= 40) return riskMedium;
    return riskLow;
  }
}

class AppTheme {
  static ThemeData get monochromeTheme {
    final base = ThemeData.light(useMaterial3: true);
    return base.copyWith(
      scaffoldBackgroundColor: AppColors.obsidian,
      colorScheme: const ColorScheme.light(
        primary: AppColors.cobalt,
        onPrimary: Colors.white,
        secondary: AppColors.electricBlue,
        onSecondary: Colors.white,
        surface: AppColors.surface,
        onSurface: AppColors.textPrimary,
        error: AppColors.riskCritical,
      ),
      appBarTheme: const AppBarTheme(
        backgroundColor: AppColors.midnight,
        foregroundColor: AppColors.textPrimary,
        surfaceTintColor: Colors.transparent,
        elevation: 0,
        scrolledUnderElevation: 0,
        toolbarHeight: 58,
        titleSpacing: 16,
        centerTitle: false,
        shape: Border(bottom: BorderSide(color: AppColors.border, width: 1)),
        titleTextStyle: TextStyle(
          color: AppColors.textPrimary,
          fontSize: 18,
          fontWeight: FontWeight.w700,
          letterSpacing: -0.3,
        ),
      ),
      cardTheme: CardThemeData(
        color: AppColors.surface,
        elevation: 0,
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(14),
          side: const BorderSide(color: AppColors.border, width: 1),
        ),
      ),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: AppColors.midnight,
        surfaceTintColor: Colors.transparent,
        indicatorColor: const Color(0xFFEAECEF),
        labelTextStyle: WidgetStateProperty.resolveWith((states) {
          final selected = states.contains(WidgetState.selected);
          return TextStyle(
            fontSize: 11,
            fontWeight: selected ? FontWeight.w700 : FontWeight.w500,
            color: selected ? AppColors.textPrimary : AppColors.textMuted,
          );
        }),
        iconTheme: WidgetStateProperty.resolveWith((states) {
          final selected = states.contains(WidgetState.selected);
          return IconThemeData(
            color: selected ? AppColors.textPrimary : AppColors.textMuted,
            size: 22,
          );
        }),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: AppColors.surfaceElevated,
        contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 13),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(10),
          borderSide: const BorderSide(color: AppColors.border),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(10),
          borderSide: const BorderSide(color: AppColors.border),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(10),
          borderSide: const BorderSide(color: AppColors.cobalt, width: 1.5),
        ),
        labelStyle: const TextStyle(color: AppColors.textSecondary, fontSize: 13),
        hintStyle: const TextStyle(color: AppColors.textMuted, fontSize: 13),
      ),
      elevatedButtonTheme: ElevatedButtonThemeData(
        style: ElevatedButton.styleFrom(
          backgroundColor: AppColors.cobalt,
          foregroundColor: Colors.white,
          elevation: 0,
          padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 13),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
          textStyle: const TextStyle(fontWeight: FontWeight.w600, fontSize: 14),
        ),
      ),
      chipTheme: ChipThemeData(
        backgroundColor: AppColors.midnight,
        selectedColor: const Color(0xFFE8EAEE),
        side: const BorderSide(color: AppColors.border),
        labelStyle: const TextStyle(color: AppColors.textPrimary, fontSize: 12),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
      ),
      tabBarTheme: const TabBarThemeData(
        labelColor: AppColors.textPrimary,
        unselectedLabelColor: AppColors.textMuted,
        indicatorColor: AppColors.cobalt,
      ),
      dividerTheme: const DividerThemeData(color: AppColors.border, thickness: 1),
    );
  }
}
