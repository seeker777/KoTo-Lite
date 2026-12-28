#!/usr/bin/env python3
"""kotolite r4: drop the two self-shipped crypto/TLS natives (conscrypt, secp256k1)."""
import os, re, sys

R = sys.argv[1] if len(sys.argv) > 1 else '.'
APP = R + '/app/src/main/kotlin/org/skepsun/kototoro'

def rd(p):
    with open(p) as f: return f.read()

def wr(p, s):
    with open(p, 'w') as f: f.write(s)

def rep(p, old, new=''):
    s = rd(p)
    assert old in s, '%s: not found %r' % (os.path.basename(p), old[:100])
    wr(p, s.replace(old, new, 1)); return True

# conscrypt: only ever installed as the JVM provider on API < 29; the platform provider serves the rest.
rep(R + '/app/build.gradle', '\timplementation libs.conscrypt.android\n', '')
p = APP + '/core/BaseApp.kt'
rep(p, 'import org.conscrypt.Conscrypt\n', '')
rep(p, '''        // TLS 1.3 support for Android < 10
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q) {
            try {
                Security.insertProviderAt(Conscrypt.newProvider(), 1)
            } catch (e: Throwable) {
                // Ignore
            }
        }
''', '')

# secp256k1: the Nostr keys that needed it went with the community screen.
p = R + '/core-net/build.gradle'
rep(p, '\t\t\t\timplementation libs.secp256k1.kmp\n', '')
rep(p, '\t\t\t\timplementation libs.secp256k1.kmp.jni.android\n', '')
rep(p, '\t\t\t\timplementation libs.secp256k1.kmp.jni.jvm\n', '')

# proguard keeps for classes that no longer exist
p = R + '/app/proguard-rules.pro'
s = rd(p)
s = s.replace('-dontwarn org.conscrypt.**\n', '')
lines = s.split('\n')
out = []
in_block = False
for l in lines:
    if in_block:
        if l.strip() == '}':
            in_block = False
        continue
    if re.search(r'acinq|secp256k1', l, re.I):
        body = l.split('#')[0]
        if '{' in body and '}' not in body:
            in_block = True
        continue
    out.append(l)
wr(p, '\n'.join(out))

print('r4 crypto done')
