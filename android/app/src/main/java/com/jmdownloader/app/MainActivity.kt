package com.jmdownloader.app

import android.Manifest
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.Icon
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import kotlinx.coroutines.launch
import com.jmdownloader.app.ui.LocalContainer
import com.jmdownloader.app.ui.detail.DetailScreen
import com.jmdownloader.app.ui.library.LibraryScreen
import com.jmdownloader.app.ui.reader.ReaderScreen
import com.jmdownloader.app.ui.search.SearchScreen
import com.jmdownloader.app.ui.settings.SettingsScreen
import com.jmdownloader.app.ui.theme.JMTheme

val LocalToast = staticCompositionLocalOf<(String) -> Unit> { {} }

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        val container = (application as JMApp).container
        setContent {
            JMTheme {
                CompositionLocalProvider(LocalContainer provides container) {
                    MainScreen()
                }
            }
        }
    }
}

private data class Tab(val route: String, val label: String, val icon: androidx.compose.ui.graphics.vector.ImageVector)

private val TABS = listOf(
    Tab("library", "仓库", Icons.Filled.Home),
    Tab("search", "搜索", Icons.Filled.Search),
    Tab("settings", "设置", Icons.Filled.Settings),
)

@Composable
fun MainScreen() {
    val navController = rememberNavController()
    val backStack by navController.currentBackStackEntryAsState()
    val currentRoute = backStack?.destination?.route
    val showBottomBar = currentRoute in TABS.map { it.route }
    val snackbar = remember { SnackbarHostState() }
    val scope = rememberCoroutineScope()
    val showToast: (String) -> Unit = { message ->
        scope.launch {
            snackbar.currentSnackbarData?.dismiss()
            snackbar.showSnackbar(message)
        }
    }

    // 通知权限（Android 13+），用于显示下载进度通知
    val permissionLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {}
    LaunchedEffect(Unit) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            permissionLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
        }
    }

    Scaffold(
        modifier = Modifier.fillMaxSize(),
        snackbarHost = { SnackbarHost(snackbar) },
        containerColor = com.jmdownloader.app.ui.theme.Bg,
        bottomBar = {
            if (showBottomBar) {
                NavigationBar(containerColor = Color(0xFF0F1013)) {
                    TABS.forEach { tab ->
                        NavigationBarItem(
                            selected = currentRoute == tab.route,
                            onClick = {
                                navController.navigate(tab.route) {
                                    popUpTo(navController.graph.startDestinationId) { saveState = true }
                                    launchSingleTop = true
                                    restoreState = true
                                }
                            },
                            icon = { Icon(tab.icon, contentDescription = tab.label) },
                            label = { Text(tab.label) },
                        )
                    }
                }
            }
        },
    ) { padding ->
        NavHost(
            navController = navController,
            startDestination = "library",
            modifier = Modifier
                .fillMaxSize()
                .padding(padding),
        ) {
            composable("library") {
                CompositionLocalProvider(LocalToast provides showToast) {
                    LibraryScreen(
                        onOpenAlbum = { id -> navController.navigate("detail/$id/library") },
                        onGoSearch = { navController.navigate("search") { launchSingleTop = true } },
                    )
                }
            }
            composable("search") {
                CompositionLocalProvider(LocalToast provides showToast) {
                    SearchScreen(onOpenEntry = { id -> navController.navigate("detail/$id/search") })
                }
            }
            composable("settings") {
                CompositionLocalProvider(LocalToast provides showToast) {
                    SettingsScreen()
                }
            }
            composable(
                "detail/{albumId}/{mode}",
                arguments = listOf(navArgument("albumId") { type = NavType.StringType }, navArgument("mode") { type = NavType.StringType }),
            ) { entry ->
                val albumId = entry.arguments?.getString("albumId").orEmpty()
                val mode = entry.arguments?.getString("mode") ?: "library"
                CompositionLocalProvider(LocalToast provides showToast) {
                    DetailScreen(
                        albumId = albumId,
                        mode = mode,
                        onBack = { navController.popBackStack() },
                        onRead = { id -> navController.navigate("reader/$id") },
                    )
                }
            }
            composable(
                "reader/{albumId}",
                arguments = listOf(navArgument("albumId") { type = NavType.StringType }),
            ) { entry ->
                val albumId = entry.arguments?.getString("albumId").orEmpty()
                CompositionLocalProvider(LocalToast provides showToast) {
                    ReaderScreen(albumId = albumId, onBack = { navController.popBackStack() })
                }
            }
        }
    }
}

