#!/usr/bin/env python3
"""KoTo Lite r65 (deletion part only): deleting downloaded chapters shows
no message and the list updates the moment the button is tapped.

What Ahmed saw: a snackbar, "Chapters will be removed in the background",
and the chapters stayed on screen, still marked downloaded, for seconds.

Why it was slow, traced in the tree rather than guessed. The tap started
LocalChaptersRemoveService, a foreground service, and the screen heard
nothing until the very end of LocalMangaRepository.deleteChapters: the
per-title lock, findSavedContent, the file deletion itself, then
readLocalContent, which is LocalContentParser.getContent(withDetails =
true, forceRefresh = true) -- a full re-parse of the title's folder,
archives included -- and only in the finally did localStorageChanges
emit. Every one of those steps stood between the tap and the list
changing, and the snackbar existed to apologise for them.

How the list actually refreshes, because an optimistic update that the
UI ignores would be worse than none. ChaptersPagesViewModel collects
localStorageChanges into onDownloadComplete, which goes through
DetailsInteractor.updateLocal and replaces the local half of
mangaDetails; chapterSourceDetails then sees old.local.manga.chapters
!= new.local.manga.chapters, so baseChaptersFlow re-runs mapChapters.
In mapChapters a row is downloaded exactly when its chapter is in
local.manga.chapters, and ContentDetails.mergeChapters builds the
visible list from the source chapters with downloaded copies swapped
in. So removing the ids from the local half of mangaDetails is not a
cosmetic filter: the merge re-runs and a deleted chapter comes back as
its plain source row, unmarked, in its original place; in
downloaded-only view it drops out; for a purely local title the row is
gone. That is the same state the slow re-parse would eventually have
produced, computed from what the screen already knows.

What this patch does:

1. ChaptersScreenRoot: the delete action is one call,
   viewModel.deleteChapters(deletableChapterIds). No snackbar, no Toast
   fallback, no foreground service. This was the only chapter-deletion
   path in the UI -- there is no per-row delete menu; a single chapter
   is deleted by selecting it -- and the reader's chapter panel uses
   the same screen and view model, so it gets the same behaviour.
   Whole-title deletion (deleteLocal, the local list) and bookmark
   removal never showed this message and are untouched. The service
   class stays, unused: deleting it would also mean the manifest, for
   no gain.

2. ChaptersPagesViewModel.deleteChapters: capture the content first
   (the repository must be handed what the service used to be handed,
   not the already-trimmed state), trim the state synchronously, then
   delete the files in processLifecycleScope on IO. Process scope, not
   viewModelScope, on purpose: leaving the screen a second after
   tapping delete must not cancel a half-finished deletion. The price
   of dropping the foreground service is real and worth naming: no
   wake lock and no foreground protection, so if the phone kills the
   process during a huge SAF deletion the batch stops part-way and the
   index is stale until the next local rescan. For the handful of
   chapters this button is used on, starting now beats that.

3. DetailsViewModel keeps a baseLoadedDetails that the displayed state
   is rebuilt from (syncDisplayedState), and a load already in flight
   keeps the local half only when localRefreshVersion moved. So the
   optimistic trim is applied to the base as well and the version is
   bumped; otherwise a metadata sync or a finishing load during the
   deletion could put the chapters back on screen until the emit.
   onDownloadComplete already guards itself with an identity check and
   compareAndSet, so a trim landing mid-refresh just makes it retry.

Reconciliation, because optimistic must not mean invented. On success
nothing here needs to run: the repository still re-parses the folder
and emits the real result on localStorageChanges, and the existing
collector overwrites the optimistic state with the disk -- including
the all-chapters-gone case, where the emit is null and updateLocal
re-reads the (now empty or removed) root and clears the local half.
On failure the repository's own emit is NOT enough: its finally covers
only the file deletion, while the linked-directory guard and the
not-stored check throw before the try and emit nothing. So a failure
here re-reads the disk through onDownloadComplete(null) -- the
optimistic state keeps the local root, only its chapter list was
trimmed, so there is always a root to re-read -- and whatever is
actually still there comes back on screen, with the error surfaced
through the usual errorEvent. No message on success was the request;
a silent failure would be a lie.

Deliberately untouched: LocalMangaRepository itself. The per-title
lock, the linked-directory guard, deleteEmptyContentRoot, the index
delete and the forceRefresh re-parse all stay exactly as they were --
the re-parse is now only the reconciliation, off the user's path, and
shortening the lock around it would let a download and a parse race
for the same folder to save time nobody is waiting for any more. A
second delete batch for the same title still waits for that lock
before its files go, but its rows update instantly like the first.
Nothing here goes near the reader's deleted-files fallback (chapter
171) or offline reading: no file is deleted that the old code would
not have deleted, by the same ids, through the same repository call,
and the local root and its storageUri are preserved in the trimmed
state. Other screens (the local list behind this one) still update on
the repository's emit, as before; only this screen is instant.

One honest edge: if the local half carries no chapter list at all
(chapters == null), withoutLocalChapters is a no-op and the screen
waits for the emit, exactly as it did before this patch. A row can
only be marked downloaded from that list, so this should not be
reachable from the delete button, but it fails to the old behaviour
rather than to a wrong one.
"""

import pathlib

ROOT = pathlib.Path.cwd()
KOTLIN = 'app/src/main/kotlin/org/skepsun/kototoro'


def read(rel):
    return (ROOT / rel).read_text(encoding='utf-8')


def write(rel, text):
    (ROOT / rel).write_text(text, encoding='utf-8')


def replace_once(text, old, new, what):
    count = text.count(old)
    assert count == 1, 'r65 delete: %s anchor found %d times, expected 1' % (what, count)
    return text.replace(old, new, 1)


# ---------------------------------------------------------------------------
# 1. ContentDetails.withoutLocalChapters -- the trimmed state, in the one
#    place that knows how the local half is stored.
# ---------------------------------------------------------------------------
DETAILS = KOTLIN + '/details/data/ContentDetails.kt'
details = read(DETAILS)
assert 'withoutLocalChapters' not in details, 'r65 delete: already applied to ContentDetails'

details = replace_once(
    details,
    '''    internal fun withLocalContent(content: LocalContent?): ContentDetails = if (isLocal) {
        copy(
            manga = (content?.manga ?: manga.copy(chapters = emptyList())).copy(id = id),
            localContent = null,
        )
    } else {
        copy(localContent = content)
    }
''',
    '''    internal fun withLocalContent(content: LocalContent?): ContentDetails = if (isLocal) {
        copy(
            manga = (content?.manga ?: manga.copy(chapters = emptyList())).copy(id = id),
            localContent = null,
        )
    } else {
        copy(localContent = content)
    }

    /**
     * The same details with [ids] no longer downloaded, for showing a deletion the
     * moment it is asked for instead of after the folder has been re-parsed. Only the
     * local chapter list is trimmed: the local root and its storage uri stay, so the
     * disk can always be re-read from this state, and [mergeChapters] puts a deleted
     * chapter back as its plain source row. Unknown ids, no local copy and a local
     * copy without a chapter list all return this unchanged.
     */
    internal fun withoutLocalChapters(ids: Set<Long>): ContentDetails {
        val current = local ?: return this
        val chapters = current.manga.chapters ?: return this
        val remaining = chapters.filterNot { it.id in ids }
        if (remaining.size == chapters.size) return this
        return withLocalContent(current.copy(manga = current.manga.copy(chapters = remaining)))
    }
''',
    'ContentDetails.withLocalContent',
)
write(DETAILS, details)

# ---------------------------------------------------------------------------
# 2. DetailsInteractor: the view model has no LocalMangaRepository, and the
#    interactor already holds one -- no constructor or DI change anywhere.
# ---------------------------------------------------------------------------
INTERACTOR = KOTLIN + '/details/domain/DetailsInteractor.kt'
interactor = read(INTERACTOR)
assert 'fun deleteChapters' not in interactor, 'r65 delete: already applied to DetailsInteractor'

interactor = replace_once(
    interactor,
    '''    suspend fun findRemote(seed: Content) = localContentRepository.getRemoteContent(seed)
''',
    '''    suspend fun findRemote(seed: Content) = localContentRepository.getRemoteContent(seed)

    /**
     * Deletes downloaded chapters through the repository, unchanged: the per-title
     * lock, the linked-directory guard and the localStorageChanges emit that
     * reconciles every screen with the disk all stay where they were.
     */
    suspend fun deleteChapters(manga: Content, ids: Set<Long>) =
        localContentRepository.deleteChapters(manga, ids)
''',
    'DetailsInteractor.findRemote',
)
write(INTERACTOR, interactor)

# ---------------------------------------------------------------------------
# 3. ChaptersPagesViewModel.deleteChapters
# ---------------------------------------------------------------------------
VM = KOTLIN + '/details/ui/pager/ChaptersPagesViewModel.kt'
vm = read(VM)
assert 'fun deleteChapters' not in vm, 'r65 delete: already applied to ChaptersPagesViewModel'

vm = replace_once(
    vm,
    'import androidx.lifecycle.viewModelScope\n',
    'import androidx.lifecycle.viewModelScope\n'
    'import kotlinx.coroutines.CancellationException\n',
    'ChaptersPagesViewModel CancellationException import',
)
vm = replace_once(
    vm,
    'import org.skepsun.kototoro.core.util.ext.requireValue\n',
    'import org.skepsun.kototoro.core.util.ext.processLifecycleScope\n'
    'import org.skepsun.kototoro.core.util.ext.requireValue\n',
    'ChaptersPagesViewModel processLifecycleScope import',
)

vm = replace_once(
    vm,
    '''        launchLoadingJob(Dispatchers.Default) {
            deleteLocalContentUseCase(m)
            onContentRemoved.call(m)
        }
    }
''',
    '''        launchLoadingJob(Dispatchers.Default) {
            deleteLocalContentUseCase(m)
            onContentRemoved.call(m)
        }
    }

    /**
     * Deletes downloaded chapters with no message and no waiting. The rows change
     * here, synchronously -- a deleted chapter becomes its plain source row again,
     * or leaves a local or downloaded-only list -- and the files follow. They used
     * to change only after a foreground service had started, the files had gone and
     * the whole folder had been re-parsed, which is what the "removed in the
     * background" snackbar was apologising for.
     *
     * The repository still re-parses and emits the real result, and the collector in
     * init overwrites this state with the disk, so the optimistic rows are only ever
     * a head start. A failure has to re-read the disk itself: the linked-directory
     * guard and the not-stored check throw before the repository's emit, and rows
     * trimmed for a deletion that never happened would be a lie.
     */
    fun deleteChapters(chapterIds: Set<Long>) {
        if (chapterIds.isEmpty()) {
            return
        }
        // Captured before the state is trimmed: the repository gets what the service
        // used to be handed, not a content whose chapters are already gone.
        val manga = mangaDetails.value?.toContent() ?: return
        removeLocalChaptersFromState(chapterIds)
        // Process scope, not viewModelScope: leaving the screen right after tapping
        // delete must not cancel a half-finished deletion.
        processLifecycleScope.launch(Dispatchers.IO) {
            try {
                interactor.deleteChapters(manga, chapterIds)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Throwable) {
                runCatching { onDownloadComplete(null) }
                errorEvent.call(e)
            }
        }
    }

    /** Trims [chapterIds] out of the shown state; the details screen also trims its base. */
    protected open fun removeLocalChaptersFromState(chapterIds: Set<Long>) {
        mangaDetails.update { it?.withoutLocalChapters(chapterIds) }
    }
''',
    'ChaptersPagesViewModel.deleteLocal',
)
write(VM, vm)

# ---------------------------------------------------------------------------
# 4. DetailsViewModel: the base the displayed state is rebuilt from.
# ---------------------------------------------------------------------------
DVM = KOTLIN + '/details/ui/DetailsViewModel.kt'
dvm = read(DVM)
assert 'removeLocalChaptersFromState' not in dvm, 'r65 delete: already applied to DetailsViewModel'

dvm = replace_once(
    dvm,
    '''    override suspend fun onDownloadComplete(downloadedContent: LocalContent?) = localRefreshMutex.withLock {
''',
    '''    override fun removeLocalChaptersFromState(chapterIds: Set<Long>) {
        super.removeLocalChaptersFromState(chapterIds)
        // The displayed state is rebuilt from the base, and a load already in flight
        // keeps the local half only when the version moved: trim both, or a sync
        // landing during the deletion would put the chapters back until the emit.
        baseLoadedDetails = baseLoadedDetails?.withoutLocalChapters(chapterIds)
        localRefreshVersion++
    }

    override suspend fun onDownloadComplete(downloadedContent: LocalContent?) = localRefreshMutex.withLock {
''',
    'DetailsViewModel.onDownloadComplete',
)
write(DVM, dvm)

# ---------------------------------------------------------------------------
# 5. ChaptersScreenRoot: no service, no snackbar, no Toast.
# ---------------------------------------------------------------------------
SCREEN = KOTLIN + '/details/ui/pager/chapters/compose/ChaptersScreenRoot.kt'
screen = read(SCREEN)
assert 'viewModel.deleteChapters' not in screen, 'r65 delete: already applied to ChaptersScreenRoot'

screen = replace_once(
    screen,
    '''                    R.id.action_delete -> {
                        val manga = viewModel.getContentOrNull()
                        if (manga != null) {
                            LocalChaptersRemoveService.start(context, manga, deletableChapterIds)
                            try {
                                viewForSnackbar.makeSnackbar(
                                    R.string.chapters_will_removed_background,
                                    Snackbar.LENGTH_LONG,
                                ).show()
                            } catch (e: IllegalArgumentException) {
                                e.printStackTraceDebug()
                                Toast.makeText(
                                    context,
                                    R.string.chapters_will_removed_background,
                                    Toast.LENGTH_SHORT,
                                ).show()
                            }
                        }
                    }
''',
    '''                    // No message and no waiting: the rows change now, the files follow.
                    R.id.action_delete -> viewModel.deleteChapters(deletableChapterIds)
''',
    'ChaptersScreenRoot action_delete',
)
screen = replace_once(
    screen,
    'import org.skepsun.kototoro.local.ui.LocalChaptersRemoveService\n',
    '',
    'ChaptersScreenRoot service import',
)
write(SCREEN, screen)

# ---------------------------------------------------------------------------
# Post-conditions: the new path is in, the old one is out of the screen, and
# nothing the rest of these files relies on went with it.
# ---------------------------------------------------------------------------
details, interactor, vm, dvm, screen = read(DETAILS), read(INTERACTOR), read(VM), read(DVM), read(SCREEN)

assert 'chapters_will_removed_background' not in screen, 'r65 delete: snackbar still in the screen'
assert 'LocalChaptersRemoveService' not in screen, 'r65 delete: service still in the screen'
assert 'R.id.action_delete -> viewModel.deleteChapters(deletableChapterIds)' in screen
# The selection hint still uses all three, so their imports must have survived.
for fragment in ('makeSnackbar', 'Toast.makeText', 'printStackTraceDebug', 'Snackbar.LENGTH_LONG',
                 'chapter_range_selection_hint', 'selectedItemIds.clear()'):
    assert fragment in screen, 'r65 delete: screen lost ' + fragment

for fragment in ('internal fun withoutLocalChapters(ids: Set<Long>): ContentDetails',
                 'val remaining = chapters.filterNot { it.id in ids }',
                 'current.copy(manga = current.manga.copy(chapters = remaining))',
                 # The deleted-files fallback and the merge are not ours to touch.
                 'fun remoteChapterFor(chapter: ContentChapter)',
                 'private fun mergeChapters()'):
    assert fragment in details, 'r65 delete: ContentDetails missing ' + fragment

assert 'localContentRepository.deleteChapters(manga, ids)' in interactor
assert 'suspend fun updateLocal(' in interactor

for fragment in ('fun deleteChapters(chapterIds: Set<Long>)',
                 'val manga = mangaDetails.value?.toContent() ?: return',
                 'processLifecycleScope.launch(Dispatchers.IO)',
                 'runCatching { onDownloadComplete(null) }',
                 'protected open fun removeLocalChaptersFromState(chapterIds: Set<Long>)',
                 'import kotlinx.coroutines.CancellationException',
                 'import org.skepsun.kototoro.core.util.ext.processLifecycleScope',
                 # What was already working, still there.
                 'fun deleteLocal()',
                 'localStorageChanges',
                 '.collect { onDownloadComplete(it) }',
                 'old.local?.manga?.chapters == new.local?.manga?.chapters'):
    assert fragment in vm, 'r65 delete: view model missing ' + fragment
# viewModelScope would cancel the deletion when the screen is left.
assert 'launchJob(Dispatchers.IO) {\n                interactor.deleteChapters' not in vm
# The state is trimmed before the coroutine starts, not inside it.
assert vm.index('removeLocalChaptersFromState(chapterIds)\n        // Process scope') < \
    vm.index('processLifecycleScope.launch(Dispatchers.IO)')

for fragment in ('override fun removeLocalChaptersFromState(chapterIds: Set<Long>)',
                 'baseLoadedDetails = baseLoadedDetails?.withoutLocalChapters(chapterIds)',
                 'localRefreshVersion++',
                 'override suspend fun onDownloadComplete'):
    assert fragment in dvm, 'r65 delete: DetailsViewModel missing ' + fragment

# The repository is read, never written, by this patch -- and the guards the
# instant path leans on must still be in it.
repo = read(KOTLIN + '/local/data/LocalMangaRepository.kt')
for fragment in ('suspend fun deleteChapters(manga: Content, ids: Set<Long>) = lock.withLock(manga)',
                 'linkedVideoDirectoryUris',
                 'localStorageChanges.emit(updated)',
                 'forceRefresh = true'):
    assert fragment in repo, 'r65 delete: repository changed under us: ' + fragment

print('r65 delete: no background snackbar, rows trimmed from the local half the '
      'moment delete is tapped, files deleted in process scope through the unchanged '
      'repository, disk re-read on failure and on the usual emit')
