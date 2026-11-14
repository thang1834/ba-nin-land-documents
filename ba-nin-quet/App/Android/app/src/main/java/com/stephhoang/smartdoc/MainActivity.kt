package com.stephhoang.smartdoc

import android.app.Application
import android.os.Bundle
import android.view.KeyEvent
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import com.stephhoang.smartdoc.ui.Root
import com.stephhoang.smartdoc.ui.SmartDocTheme

class SmartDocApp : Application()

class MainActivity : ComponentActivity() {
    private val model: AppModel by viewModels()

    /** Nút âm lượng làm nút chụp khi camera đang mở (như app iPhone). */
    var volumeShutter: (() -> Unit)? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        com.stephhoang.smartdoc.ui.Look.load(this)
        setContent { SmartDocTheme { Root(model) } }
    }

    override fun onKeyDown(keyCode: Int, event: KeyEvent): Boolean {
        val shutter = volumeShutter
        if (shutter != null && (keyCode == KeyEvent.KEYCODE_VOLUME_DOWN || keyCode == KeyEvent.KEYCODE_VOLUME_UP)) {
            if (event.repeatCount == 0) shutter()
            return true
        }
        return super.onKeyDown(keyCode, event)
    }
}
