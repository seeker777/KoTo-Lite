#!/usr/bin/env python3
"""KoTo Lite r61: upstream Kototoro 2.6.12. Ahmed tested it: favourites
flash gone (upstream #1099 keeps poster artwork composed, refs #1090).
DB 93->94 with upstream migration. Assert base, migration, cover fix."""
import os,sys
def die(m): print('r61: '+m); sys.exit(1)
g=open('app/build.gradle',encoding='utf-8').read()
if not any(f"versionName = '{v}'" in g for v in ('2.6.12','2.7.0','2.7.1','2.7.2','2.7.3','2.7.4')): die('base is not 2.6.12 or 2.7.x')
db=open('core-db/src/commonMain/kotlin/org/skepsun/kototoro/core/db/MangaDatabase.kt',encoding='utf-8').read()
if 'DATABASE_VERSION = 94' not in db: die('db not 94')
if not os.path.exists('core-db/src/commonMain/kotlin/org/skepsun/kototoro/core/db/migrations/Migration93To94.kt'): die('migration 93->94 missing')
c=open('core-ui/src/commonMain/kotlin/org/skepsun/kototoro/list/ui/compose/SharedPosterCover.kt',encoding='utf-8').read()
if 'artworkModifier' not in c or 'same composition position' not in c: die('upstream favourites flash fix missing')
print('r61: upstream 2.6.12, DB94 migration, favourites poster fix present')

# Run13 compile fixes: merge/strip dangling references in 2.6.12
def edit(path, old, new, what):
    s=open(path,encoding='utf-8').read()
    if old not in s: die(what+' anchor missing in '+path)
    s=s.replace(old,new,1); open(path,'w',encoding='utf-8').write(s); return s

# 1) DetailsCover* exist (details/data/DetailsCoverChoice.kt, chooser, ContentDetails.readingSourceCover)
#    but merge dropped the imports in DetailsViewModel. Restore all three.
p='app/src/main/kotlin/org/skepsun/kototoro/details/ui/DetailsViewModel.kt'
s=open(p,encoding='utf-8').read()
if 'details.data.DetailsCoverOptions' not in s:
    edit(p,'import org.skepsun.kototoro.details.data.ContentDetails\n',
      'import org.skepsun.kototoro.details.data.ContentDetails\n'
      'import org.skepsun.kototoro.details.data.DetailsCoverChoice\n'
      'import org.skepsun.kototoro.details.data.DetailsCoverImage\n'
      'import org.skepsun.kototoro.details.data.DetailsCoverOptions\n','cover imports')

# 2) videoDurationMillis: method was in stripped video part of resolver; manga-only
#    chapters have no video duration. Restore as null so stats keep pages/bytes.
p='app/src/main/kotlin/org/skepsun/kototoro/details/domain/LocalChapterStatsResolver.kt'
s=open(p,encoding='utf-8').read()
if 'fun videoDurationMillis' not in s:
    edit(p,'    /** Sums the files behind [pages];',
      '    /** Manga/manhwa only: downloaded chapters are image chapters, no video duration. */\n'
      '    suspend fun videoDurationMillis(chapter: ContentChapter, videoStatsUri: String? = null): Long? = null\n\n'
      '    /** Sums the files behind [pages];','videoDurationMillis')

# 3) cloudstreamRuntimeManager: Cloudstream engine stripped long ago; new 2.6.12
#    observeRegisteredSources() combined its flow (value unused, '_'). Drop flow+param.
p='app/src/main/kotlin/org/skepsun/kototoro/explore/data/ContentSourcesRepository.kt'
s=open(p,encoding='utf-8').read()
if 'cloudstreamRuntimeManager' in s:
    edit(p,'        cloudstreamRuntimeManager.sources,\n    ) { _, _, external, json, _ ->',
      '    ) { _, _, external, json ->','cloudstream flow')

# Post-conditions
for path,bad in [('app/src/main/kotlin/org/skepsun/kototoro/explore/data/ContentSourcesRepository.kt','cloudstreamRuntimeManager')]:
    if bad in open(path,encoding='utf-8').read(): die(bad+' still present')
print('r61: cover imports restored, video duration null, cloudstream flow removed')
