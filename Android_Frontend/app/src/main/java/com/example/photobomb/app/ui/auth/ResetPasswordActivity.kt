package com.example.photobomb.app.ui.auth

import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.os.Bundle
import android.os.SystemClock
import android.util.Patterns
import android.view.inputmethod.EditorInfo
import android.widget.EditText
import android.widget.Toast
import androidx.activity.SystemBarStyle
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.isVisible
import androidx.core.widget.doAfterTextChanged
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import com.example.photobomb.R
import com.example.photobomb.app.core.network.NetworkModule
import com.example.photobomb.app.data.datastore.AuthPreferences
import com.example.photobomb.app.data.repository.AuthRepository
import com.example.photobomb.databinding.ActivityResetPasswordBinding
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.launch

/**
 * Step 1 asks for the email and sends a code to Telegram.
 * Step 2 takes the code and the new password.
 */
class ResetPasswordActivity : AppCompatActivity() {

    private lateinit var binding: ActivityResetPasswordBinding

    // The user leaves for Telegram to read the code, so Android may
    // close the app. This brings them back to the right step.
    private var restoredCodeSent = false
    private var restoredResendAt = 0L

    private val viewModel: ResetPasswordViewModel by viewModels {
        ResetPasswordViewModel.factory(
            AuthRepository(
                NetworkModule.authApi(applicationContext),
                AuthPreferences(applicationContext)
            ),
            restoredCodeSent,
            restoredResendAt
        )
    }

    override fun onCreate(
        savedInstanceState: Bundle?
    ) {
        super.onCreate(savedInstanceState)

        val systemBarStyle =
            SystemBarStyle.dark(Color.TRANSPARENT)

        enableEdgeToEdge(
            statusBarStyle = systemBarStyle,
            navigationBarStyle = systemBarStyle
        )

        binding =
            ActivityResetPasswordBinding.inflate(layoutInflater)

        setContentView(binding.root)

        applyAuthInsets(
            root = binding.root,
            header = binding.brand.header,
            form = binding.form
        )

        binding.brand.tvTitle.setText(R.string.reset_title)

        restoredCodeSent =
            savedInstanceState
                ?.getBoolean(STATE_CODE_SENT)
                ?: false

        restoredResendAt =
            savedInstanceState
                ?.getLong(STATE_RESEND_AT)
                ?: 0L

        if (savedInstanceState == null) {
            binding.etEmail.setText(
                intent.getStringExtra(EXTRA_EMAIL)
            )
        }

        binding.etEmail.doAfterTextChanged {
            binding.tilEmail.error = null
            viewModel.clearError()
        }

        binding.etCode.doAfterTextChanged {
            binding.tilCode.error = null
            viewModel.clearError()
        }

        binding.etPassword.doAfterTextChanged {
            binding.tilPassword.error = null
            viewModel.clearError()
        }

        submitOnDone(binding.etEmail)
        submitOnDone(binding.etPassword)

        binding.btnSubmit.setOnClickListener {
            submit()
        }

        binding.tvResend.setOnClickListener {
            binding.etCode.text?.clear()
            viewModel.sendCode(email())
        }

        binding.tvBackToLogin.setOnClickListener {
            finish()
        }

        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                viewModel.uiState.collectLatest { state ->
                    render(state)
                    runResendCountdown(state)
                }
            }
        }
    }

    override fun onSaveInstanceState(
        outState: Bundle
    ) {
        super.onSaveInstanceState(outState)

        outState.putBoolean(
            STATE_CODE_SENT,
            viewModel.uiState.value.codeSent
        )

        outState.putLong(
            STATE_RESEND_AT,
            viewModel.uiState.value.resendAt
        )
    }

    private fun submitOnDone(
        field: EditText
    ) {
        field.setOnEditorActionListener { _, actionId, _ ->

            if (actionId == EditorInfo.IME_ACTION_DONE) {
                submit()
            }

            // Let the system close the keyboard as usual.
            false
        }
    }

    private fun email(): String =
        binding.etEmail.text
            .toString()
            .trim()

    private fun submit() {

        if (viewModel.uiState.value.codeSent) {
            submitNewPassword()
        } else {
            submitEmail()
        }
    }

    private fun submitEmail() {

        val valid =
            Patterns.EMAIL_ADDRESS
                .matcher(email())
                .matches()

        if (valid) {
            viewModel.sendCode(email())
        } else {
            binding.tilEmail.error =
                getString(R.string.login_error_email)
        }
    }

    private fun submitNewPassword() {

        val code =
            binding.etCode.text.toString()

        val password =
            binding.etPassword.text.toString()

        val codeValid =
            code.length == CODE_LENGTH

        // The backend's limit is 72 bytes, not letters.
        val passwordValid =
            password.length >= MIN_PASSWORD_LENGTH &&
                    password.toByteArray().size <= MAX_PASSWORD_BYTES

        binding.tilCode.error =
            if (codeValid) null
            else getString(R.string.reset_error_code)

        binding.tilPassword.error =
            if (passwordValid) null
            else getString(R.string.reset_error_password)

        if (codeValid && passwordValid) {
            viewModel.resetPassword(
                email(),
                code,
                password
            )
        }
    }

    private fun render(
        state: ResetPasswordUiState
    ) {
        if (state.isDone) {

            Toast.makeText(
                this,
                R.string.reset_done,
                Toast.LENGTH_LONG
            ).show()

            finish()
            return
        }

        binding.tilEmail.isVisible = !state.codeSent
        binding.tilCode.isVisible = state.codeSent
        binding.tilPassword.isVisible = state.codeSent
        binding.tvResend.isVisible = state.codeSent

        binding.tvInfo.setText(
            if (state.codeSent) R.string.reset_info_code
            else R.string.reset_info_email
        )

        binding.btnSubmit.setText(
            when {
                state.isLoading -> R.string.reset_loading
                state.codeSent -> R.string.reset_submit
                else -> R.string.reset_send_code
            }
        )

        binding.tvError.text = state.error
        binding.tvError.isVisible = state.error != null

        binding.progressBar.isVisible = state.isLoading
        binding.btnSubmit.isEnabled = !state.isLoading
        binding.tilEmail.isEnabled = !state.isLoading
        binding.tilCode.isEnabled = !state.isLoading
        binding.tilPassword.isEnabled = !state.isLoading
    }

    /** Keeps "Send a new code" disabled until the wait is over. */
    private suspend fun runResendCountdown(
        state: ResetPasswordUiState
    ) {
        while (true) {

            // The clock restarts with the phone, so never wait
            // longer than the full time.
            val remaining =
                (state.resendAt - SystemClock.elapsedRealtime())
                    .coerceAtMost(ResetPasswordViewModel.RESEND_WAIT_MS)

            if (remaining <= 0) break

            // Round up, so it never shows 0
            val seconds = (remaining + 999) / 1000

            binding.tvResend.isEnabled = false
            binding.tvResend.alpha = 0.5f
            binding.tvResend.text =
                getString(R.string.reset_resend_wait, seconds)

            delay(remaining - (seconds - 1) * 1000)
        }

        binding.tvResend.isEnabled = !state.isLoading
        binding.tvResend.alpha = 1f
        binding.tvResend.setText(R.string.reset_resend)
    }

    companion object {

        private const val EXTRA_EMAIL = "email"
        private const val STATE_CODE_SENT = "code_sent"
        private const val STATE_RESEND_AT = "resend_at"

        private const val CODE_LENGTH = 6
        private const val MIN_PASSWORD_LENGTH = 6
        private const val MAX_PASSWORD_BYTES = 72

        fun intent(
            context: Context,
            email: String,
        ): Intent =
            Intent(
                context,
                ResetPasswordActivity::class.java
            ).putExtra(
                EXTRA_EMAIL,
                email
            )
    }
}
