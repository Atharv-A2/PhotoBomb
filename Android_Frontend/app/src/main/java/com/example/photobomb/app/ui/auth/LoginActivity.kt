package com.example.photobomb.app.ui.auth

import android.content.Intent
import android.graphics.Color
import android.os.Bundle
import android.util.Patterns
import android.view.inputmethod.EditorInfo
import androidx.activity.SystemBarStyle
import androidx.activity.enableEdgeToEdge
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.isVisible
import androidx.core.widget.doAfterTextChanged
import androidx.lifecycle.lifecycleScope
import com.example.photobomb.MainActivity
import com.example.photobomb.R
import com.example.photobomb.app.core.network.NetworkModule
import com.example.photobomb.app.data.datastore.AuthPreferences
import com.example.photobomb.app.data.repository.AuthRepository
import com.example.photobomb.databinding.ActivityLoginBinding
import kotlinx.coroutines.launch

class LoginActivity :
    AppCompatActivity() {

    private lateinit var binding:
            ActivityLoginBinding

    private lateinit var viewModel:
            AuthViewModel

    override fun onCreate(
        savedInstanceState: Bundle?
    ) {
        super.onCreate(
            savedInstanceState
        )

        val systemBarStyle =
            SystemBarStyle.dark(
                Color.TRANSPARENT
            )

        enableEdgeToEdge(
            statusBarStyle = systemBarStyle,
            navigationBarStyle = systemBarStyle
        )

        binding =
            ActivityLoginBinding.inflate(
                layoutInflater
            )

        setContentView(
            binding.root
        )

        applyAuthInsets(
            root = binding.root,
            header = binding.brand.header,
            form = binding.form
        )

        val prefs =
            AuthPreferences(
                applicationContext
            )

        val repository =
            AuthRepository(
                NetworkModule.authApi(
                    applicationContext
                ),
                prefs
            )

        viewModel =
            AuthViewModel(
                repository
            )

        lifecycleScope.launch {

            viewModel.uiState.collect {

                showLoading(
                    it.isLoading
                )

                binding.tvError.text =
                    it.error

                binding.tvError.isVisible =
                    it.error != null

                if (
                    it.isLoggedIn
                ) {

                    startActivity(
                        Intent(
                            this@LoginActivity,
                            MainActivity::class.java
                        )
                    )

                    finish()
                }
            }
        }

        binding.etEmail.doAfterTextChanged {
            binding.tilEmail.error = null
            binding.tvError.isVisible = false
        }

        binding.etPassword.doAfterTextChanged {
            binding.tilPassword.error = null
            binding.tvError.isVisible = false
        }

        binding.etPassword.setOnEditorActionListener { _, actionId, _ ->

            if (
                actionId == EditorInfo.IME_ACTION_DONE
            ) {
                submit()
            }

            // Let the system close the keyboard as usual.
            false
        }

        binding.btnLogin.setOnClickListener {
            submit()
        }

        binding.tvForgot.setOnClickListener {
            startActivity(
                ResetPasswordActivity.intent(
                    this,
                    binding.etEmail.text
                        .toString()
                        .trim()
                )
            )
        }
    }

    private fun submit() {

        // Ignore repeat submits while a login is running.
        if (!binding.btnLogin.isEnabled) return

        val email =
            binding.etEmail.text
                .toString()
                .trim()

        val password =
            binding.etPassword.text
                .toString()

        val emailValid =
            Patterns.EMAIL_ADDRESS
                .matcher(email)
                .matches()

        binding.tilEmail.error =
            if (emailValid) null
            else getString(R.string.login_error_email)

        binding.tilPassword.error =
            if (password.isNotEmpty()) null
            else getString(R.string.login_error_password)

        if (
            emailValid && password.isNotEmpty()
        ) {
            viewModel.login(
                email,
                password
            )
        }
    }

    private fun showLoading(
        loading: Boolean
    ) {
        binding.progressBar.isVisible = loading
        binding.btnLogin.isEnabled = !loading
        binding.tilEmail.isEnabled = !loading
        binding.tilPassword.isEnabled = !loading
        binding.tvForgot.isEnabled = !loading

        binding.btnLogin.setText(
            if (loading) R.string.login_button_loading
            else R.string.login_button
        )
    }
}
