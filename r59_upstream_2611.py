#!/usr/bin/env python3
"""KoTo Lite r59: same app on upstream Kototoro 2.6.11.

2.6.10->2.6.11 upstream diff is 22 files: version bump, Android video
player fixes (codec-less Aniyomi loopback DASH, episode scrolling/contrast),
video tests/strings, one iOS Swift fix. No manga, database or settings
change. The manga-only merge deletes the modified player files, but files
upstream *added* (absent from fork and merge base) are kept by the merge
resolver and would dangle against the removed player. Remove exactly those
new video files/tests and assert nothing remaining references them.
"""
import os, sys
def die(m): print('r59: '+m); sys.exit(1)
gradle=open('app/build.gradle',encoding='utf-8').read()
if not any(f"versionName = '{v}'" in gradle for v in ('2.6.11','2.6.12','2.7.0','2.7.1','2.7.2','2.7.3','2.7.4')): die('base is not upstream 2.6.11/2.6.12')
db='core-db/src/commonMain/kotlin/org/skepsun/kototoro/core/db/MangaDatabase.kt'
if not any(f'DATABASE_VERSION = {v}' in open(db,encoding='utf-8').read() for v in (93,94)): die('database version changed; check migration')
APP='app/src/main/kotlin/org/skepsun/kototoro/video'
TEST='app/src/test/kotlin/org/skepsun/kototoro/video'
DANGLING=[
 APP+'/domain/PlaybackVideoCatalog.kt',
 APP+'/player/AniyomiLoopbackDashInitClient.kt',
 APP+'/player/AniyomiLoopbackDashManifestParser.kt',
 APP+'/player/AniyomiLoopbackDashPreparation.kt',
 TEST+'/domain/PlaybackVideoCatalogTest.kt',
 TEST+'/player/AniyomiLoopbackDashInitClientTest.kt',
 TEST+'/player/AniyomiLoopbackDashLocationTest.kt',
 TEST+'/player/AniyomiLoopbackDashPreparationTest.kt',
 TEST+'/player/NextLibVideoRendererCapabilitiesTest.kt',
]
for p in DANGLING:
    if os.path.exists(p): os.remove(p); print('r59: removed '+p)
TOKENS=('PlaybackVideoCatalog','AniyomiLoopbackDash','NextLibVideoRendererCapabilities')
for root in ('app/src','core-ui/src','core-domain/src','core-library/src'):
    for folder,_d,files in os.walk(root):
        for name in files:
            if not name.endswith('.kt'): continue
            p=os.path.join(folder,name)
            try: t=open(p,encoding='utf-8').read()
            except UnicodeDecodeError: continue
            for tok in TOKENS:
                if tok in t: die(f'{p} still references {tok}')
print('r59: rebuilt on upstream 2.6.11 (video/iOS-only upstream diff, manga untouched)')
