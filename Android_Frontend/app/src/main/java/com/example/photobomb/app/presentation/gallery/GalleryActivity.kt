package com.example.photobomb.app.presentation.gallery

import android.os.Bundle
import androidx.activity.SystemBarStyle
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.isVisible
import androidx.core.view.updatePadding
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import androidx.paging.LoadState
import androidx.recyclerview.widget.GridLayoutManager
import com.example.photobomb.app.core.network.NetworkModule
import com.example.photobomb.app.data.local.database.DatabaseProvider
import com.example.photobomb.app.data.local.entity.UploadStatus
import com.example.photobomb.app.data.repository.GalleryRepository
import com.example.photobomb.app.data.repository.UploadQueueRepository
import com.example.photobomb.app.presentation.upload.UploadQueueBottomSheet
import com.example.photobomb.app.presentation.upload.UploadQueueViewModel
import com.example.photobomb.app.presentation.upload.UploadQueueViewModelFactory
import com.example.photobomb.app.presentation.viewer.ViewerActivity
import com.example.photobomb.app.upload.worker.UploadManager
import com.example.photobomb.databinding.ActivityGalleryBinding
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.launch

class GalleryActivity : AppCompatActivity() {
    private lateinit var binding: ActivityGalleryBinding

    private lateinit var adapter: GalleryAdapter

    private val uploadViewModel:

            UploadQueueViewModel

            by viewModels {

                UploadQueueViewModelFactory(
                    UploadQueueRepository(
                        DatabaseProvider
                            .getDatabase(applicationContext)
                            .uploadQueueDao()
                    )
                )
            }

    private val viewModel: GalleryViewModel by viewModels {

        GalleryViewModelFactory(

            GalleryRepository(

                NetworkModule.galleryApi(this)
            )
        )
    }

    private val picker =
        registerForActivityResult(

            ActivityResultContracts
                .OpenMultipleDocuments()

        ) { uris ->

            if (uris.isEmpty()) {
                return@registerForActivityResult
            }

            uris.forEach { uri ->

                contentResolver.takePersistableUriPermission(
                    uri,
                    android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION
                )
            }

            lifecycleScope.launch {

                UploadManager.enqueue(
                    this@GalleryActivity,
                    uris
                )

                showUploads()
            }
        }

    override fun onCreate(
        savedInstanceState: Bundle?
    ) {
        super.onCreate(savedInstanceState)

        // The gallery is always dark, so keep the system bar icons light.
        val systemBarStyle =
            SystemBarStyle.dark(
                android.graphics.Color.TRANSPARENT
            )

        enableEdgeToEdge(
            statusBarStyle = systemBarStyle,
            navigationBarStyle = systemBarStyle
        )

        binding =
            ActivityGalleryBinding.inflate(
                layoutInflater
            )

        setContentView(binding.root)

        applySystemBarInsets()

        adapter =
            GalleryAdapter {
                val intent =
                    android.content.Intent(
                        this,
                        ViewerActivity::class.java
                    )

                intent.putExtra(
                    ViewerActivity.EXTRA_MEDIA_ID,
                    it.id
                )

                startActivity(
                    intent
                )
            }

        binding.recyclerGallery.layoutManager =
            GridLayoutManager(this, 3).apply {

                spanSizeLookup = object : GridLayoutManager.SpanSizeLookup() {

                    override fun getSpanSize(position: Int): Int {

                        return when (adapter.peek(position)) {
                            is GalleryUiModel.Header -> spanCount
                            else -> 1
                        }
                    }
                }
            }

        binding.recyclerGallery.adapter = adapter

        binding.uploadSummaryView.root.setOnClickListener {

            UploadQueueBottomSheet()

                .show(

                    supportFragmentManager,

                    "uploads"
                )
        }

        binding.swipeRefresh.setOnRefreshListener {
            viewModel.refreshGallery()
        }

        lifecycleScope.launch {

            adapter.addLoadStateListener { loadState ->

                val isRefreshing = loadState.refresh is LoadState.Loading

                binding.galleryLoading.isVisible =
                    isRefreshing && adapter.itemCount == 0

                binding.swipeRefresh.isRefreshing =
                    isRefreshing && adapter.itemCount > 0

                if (loadState.refresh is LoadState.Error) {
                    binding.swipeRefresh.isRefreshing = false

                    android.widget.Toast.makeText(
                        this@GalleryActivity,
                        (
                                loadState.refresh
                                        as LoadState.Error
                                ).error.message,

                        android.widget.Toast.LENGTH_SHORT
                    ).show()
                }
            }
        }

        lifecycleScope.launch {
            repeatOnLifecycle(
                Lifecycle.State.STARTED
            ) {
                viewModel.galleryPagingData.collectLatest {
                    adapter.submitData(it)
                }
            }
        }

        lifecycleScope.launch {

            uploadViewModel.uiState.collect { state ->

                val activeUploads =
                    state.uploads.count {

                        when (it.status) {
                            UploadStatus.QUEUED,
                            UploadStatus.UPLOADING,
                            UploadStatus.PROCESSING,
                            UploadStatus.UPLOADING_TELEGRAM -> true
                            UploadStatus.COMPLETED,
                            UploadStatus.FAILED -> false
                        }
                    }

                binding.uploadSummaryView.root.isVisible =
                    activeUploads > 0

                val uploading =
                    state.uploads.count {
                        it.status == UploadStatus.UPLOADING
                    }

                val processing =
                    state.uploads.count {
                        it.status == UploadStatus.PROCESSING
                    }

                val telegram =
                    state.uploads.count {
                        it.status == UploadStatus.UPLOADING_TELEGRAM
                    }

                val queued =
                    state.uploads.count {
                        it.status == UploadStatus.QUEUED
                    }

                binding.uploadSummaryView.textSummary.text =
                    when {
                        uploading > 0 -> "Uploading $uploading item(s)"
                        processing > 0 -> "Processing $processing item(s)"
                        telegram > 0 -> "Uploading to Telegram $telegram item(s)"
                        queued > 0 -> "Queued $queued item(s)"
                        else -> "Uploading"
                    }

                val completed = state.uploads.count {
                        it.status == UploadStatus.COMPLETED
                    }

                if (activeUploads == 0 && completed > 0) {
                    lifecycleScope.launch {
                        delay(500)
                        viewModel.refreshGallery()
                    }
                }
            }

        }

        binding.fabUpload.setOnClickListener {

            picker.launch(
                arrayOf(
                    "image/*",
                    "video/*"
                )
            )
        }
    }

    /**
     * Keeps content clear of the status bar, navigation bar and
     * camera cutout, using the sizes reported by the device.
     */
    private fun applySystemBarInsets() {

        val topbarPaddingTop =
            binding.topbar.paddingTop

        ViewCompat.setOnApplyWindowInsetsListener(
            binding.root
        ) { root, insets ->

            val bars =
                insets.getInsets(
                    WindowInsetsCompat.Type.systemBars()
                            or WindowInsetsCompat.Type.displayCutout()
                )

            root.updatePadding(
                left = bars.left,
                right = bars.right,
                bottom = bars.bottom
            )

            // Pad the header itself so its background
            // still fills the area behind the status bar.
            binding.topbar.updatePadding(
                top = topbarPaddingTop + bars.top
            )

            insets
        }
    }

    private fun showUploads() {

        val tag = "uploads"

        if (supportFragmentManager.findFragmentByTag(tag) == null) {

            UploadQueueBottomSheet()
                .show(
                    supportFragmentManager,
                    tag
                )
        }
    }
}