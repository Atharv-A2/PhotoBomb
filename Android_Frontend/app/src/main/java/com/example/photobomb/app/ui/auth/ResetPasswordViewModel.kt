package com.example.photobomb.app.ui.auth

import android.os.SystemClock
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import com.example.photobomb.app.core.utils.Resource
import com.example.photobomb.app.data.repository.AuthRepository
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch

data class ResetPasswordUiState(
    val codeSent: Boolean = false,
    // When a new code can be requested, on the elapsedRealtime clock
    val resendAt: Long = 0L,
    val isLoading: Boolean = false,
    val isDone: Boolean = false,
    val error: String? = null,
)

class ResetPasswordViewModel(
    private val repository: AuthRepository,
    codeSent: Boolean,
    resendAt: Long,
) : ViewModel() {

    private val _uiState =
        MutableStateFlow(
            ResetPasswordUiState(
                codeSent = codeSent,
                resendAt = resendAt
            )
        )

    val uiState: StateFlow<ResetPasswordUiState> = _uiState

    fun sendCode(
        email: String
    ) = run(
        onSuccess = {
            it.copy(
                codeSent = true,
                resendAt =
                    SystemClock.elapsedRealtime() + RESEND_WAIT_MS
            )
        }
    ) {
        repository.sendResetCode(email)
    }

    fun resetPassword(
        email: String,
        code: String,
        newPassword: String,
    ) = run(
        onSuccess = { it.copy(isDone = true) }
    ) {
        repository.resetPassword(
            email,
            code,
            newPassword
        )
    }

    fun clearError() {
        _uiState.value =
            _uiState.value.copy(error = null)
    }

    private fun run(
        onSuccess: (ResetPasswordUiState) -> ResetPasswordUiState,
        request: suspend () -> Resource<Unit>,
    ) {
        if (_uiState.value.isLoading) return

        val before =
            _uiState.value.copy(error = null)

        _uiState.value =
            before.copy(isLoading = true)

        viewModelScope.launch {

            _uiState.value =
                when (val result = request()) {
                    is Resource.Error ->
                        before.copy(error = result.message)

                    else ->
                        onSuccess(before)
                }
        }
    }

    companion object {

        // Keep in step with RESEND_WAIT_SECONDS in the backend
        const val RESEND_WAIT_MS = 60_000L

        fun factory(
            repository: AuthRepository,
            codeSent: Boolean,
            resendAt: Long,
        ): ViewModelProvider.Factory =
            viewModelFactory {
                initializer {
                    ResetPasswordViewModel(
                        repository,
                        codeSent,
                        resendAt
                    )
                }
            }
    }
}
