package com.example.photobomb.app.ui.auth

import android.view.View
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.updatePadding

/**
 * Keeps the login and reset forms clear of the system bars,
 * camera cutout and on-screen keyboard.
 */
fun applyAuthInsets(
    root: View,
    header: View,
    form: View,
) {
    val headerTop = header.paddingTop
    val formSide = form.paddingLeft

    ViewCompat.setOnApplyWindowInsetsListener(root) { view, insets ->

        val bars =
            insets.getInsets(
                WindowInsetsCompat.Type.systemBars()
                        or WindowInsetsCompat.Type.displayCutout()
                        or WindowInsetsCompat.Type.ime()
            )

        view.updatePadding(
            bottom = bars.bottom
        )

        // Pad the content, not the root, so the header
        // colour still reaches the screen edges.
        header.updatePadding(
            top = headerTop + bars.top
        )

        form.updatePadding(
            left = formSide + bars.left,
            right = formSide + bars.right
        )

        insets
    }
}
