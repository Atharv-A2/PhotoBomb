package com.example.photobomb.app.core.network

import com.example.photobomb.app.data.repository.AuthRepository
import kotlinx.coroutines.runBlocking
import okhttp3.Authenticator
import okhttp3.Request
import okhttp3.Response
import okhttp3.Route

class TokenAuthenticator(
    private val repository:
    AuthRepository
) : Authenticator {

    override fun authenticate(
        route: Route?,
        response: Response
    ): Request? {

        if (responseCount(response) >= 2) {
            return null
        }

        // Each refresh token works only once. When several requests
        // get a 401 together, the first one refreshes and the others
        // wait here, then reuse the new access token.
        val token =
            synchronized(this) {

                val current = currentToken()

                val alreadyRefreshed =
                    !current.isNullOrBlank() &&
                        response.request.header("Authorization") !=
                        "Bearer $current"

                if (alreadyRefreshed) {
                    current
                } else {

                    val refreshed =
                        runBlocking {
                            repository.refreshToken()
                        }

                    if (refreshed) currentToken() else null
                }
            } ?: return null

        return response.request
            .newBuilder()
            .header(
                "Authorization",
                "Bearer $token"
            )
            .build()
    }

    private fun currentToken(): String? =
        runBlocking {
            repository.getAccessToken()
        }

    private fun responseCount(
        response: Response
    ): Int {

        var result = 1

        var current =
            response.priorResponse

        while (current != null) {

            result++

            current =
                current.priorResponse
        }

        return result
    }
}