import { createApp } from 'vue'
import App from './App.vue'
import { applyFontScale } from './fontScale.js'
import './tokens.css'
import './style.css'

applyFontScale()
createApp(App).mount('#app')
