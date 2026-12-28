"""English only: one language in the APK, no language picker, English whatever the phone says."""
import re

APP = 'app/src/main/kotlin/org/skepsun/kototoro'
SETTINGS = APP + '/core/prefs/AppSettings.kt'
APPEARANCE = APP + '/settings/compose/AppearanceSettingsScreen.kt'


def rd(p):
    with open(p, encoding='utf-8') as f:
        return f.read()


def wr(p, s):
    with open(p, 'w', encoding='utf-8') as f:
        f.write(s)


# 1. the app always resolves to English, ignoring any stored choice and the system language
s = rd(SETTINGS)
old = '''    var appLocales: LocaleListCompat
        get() {
            val raw = prefs.getString(KEY_APP_LOCALE, null)
            return LocaleListCompat.forLanguageTags(raw)
        }'''
assert old in s, 'appLocales getter not found'
new = '''    var appLocales: LocaleListCompat
        get() = LocaleListCompat.forLanguageTags("en")'''
s = s.replace(old, new, 1)
wr(SETTINGS, s)
print('settings: locale pinned to English')

# 2. no language picker row
s = rd(APPEARANCE)
start = s.index('''                item {
                    SettingsChoicePreference(
                        title = stringResource(R.string.language),''')
end = s.index('                }\n', s.index('onValueChange = onAppLocaleChange,', start)) + len('                }\n')
s = s[:start] + s[end:]
wr(APPEARANCE, s)
print('appearance: language picker row removed')
