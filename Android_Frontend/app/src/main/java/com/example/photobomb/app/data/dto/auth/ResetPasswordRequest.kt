package com.example.photobomb.app.data.dto.auth

data class ResetPasswordRequest(
    val email: String,
    val code: String,
    val new_password: String
)
