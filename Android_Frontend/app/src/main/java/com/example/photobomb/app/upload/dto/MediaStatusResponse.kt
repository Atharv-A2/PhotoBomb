package com.example.photobomb.app.upload.dto

data class MediaStatusResponse(

    val media_id: String,

    val status: String,

    // Telegram upload percentage, only sent while uploading to Telegram
    val progress: Int? = null
)