/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import android.util.Log
import androidx.compose.runtime.*
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.withContext
import me.kavishdevar.librepods.R
import me.kavishdevar.librepods.core.bluetooth.aacp.EarTipFit
import me.kavishdevar.librepods.utils.MeshEvent
import me.kavishdevar.librepods.utils.SealEntry
import me.kavishdevar.librepods.utils.SealHistoryStore
import me.kavishdevar.librepods.utils.TipSizes
import me.kavishdevar.librepods.utils.meshEvents
import java.io.IOException

/** Owned by the verified pair, independent of temporary wear and primary-bud changes. */
internal class SealLog(private val store: SealHistoryStore) {
    var entries by mutableStateOf(emptyList<SealEntry>())
        private set
    var tips by mutableStateOf(TipSizes())
    var busy by mutableStateOf(true)
        private set
    var error by mutableStateOf<Int?>(null)
        private set

    suspend fun load() {
        update(R.string.seal_history_error, store::read)
        entries.lastOrNull()?.let { tips = TipSizes(it.left.tip, it.right.tip) }
    }

    suspend fun save(result: EarTipFit.Result, selection: TipSizes): MeshEvent? {
        val entry = SealEntry.from(result, selection, System.currentTimeMillis()) ?: return null
        // Once playback and volume restoration have succeeded, finish this small local write
        // even if the wearer immediately removes a bud to switch tips.
        withContext(NonCancellable) {
            update(R.string.seal_save_error) { store.append(entry) }
        }
        return if (error == null) entries.meshEvents()[entries.lastIndex] else null
    }

    suspend fun clear() {
        if (busy) return
        update(R.string.seal_clear_error) { store.clear(); emptyList() }
        if (error == null) tips = TipSizes()
    }

    private suspend fun update(message: Int, read: () -> List<SealEntry>) {
        busy = true
        try {
            entries = withContext(Dispatchers.IO) { read() }
            error = null
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (e: IOException) {
            failed(message, e)
        } catch (e: IllegalStateException) {
            failed(message, e)
        } catch (e: IllegalArgumentException) {
            failed(message, e)
        } catch (e: SecurityException) {
            failed(message, e)
        } finally {
            busy = false
        }
    }

    private fun failed(message: Int, cause: Exception) {
        // The exception message can contain the file name and its pair identifier.
        Log.w("SealLog", "Fit history unavailable (${cause.javaClass.simpleName})")
        error = message
    }
}
