import { createApp, h } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import ui from '@nuxt/ui/vue-plugin'
import App from './App.vue'
import { initAppearance } from './sang-toi'
import './main.css'

// Sáng/tối theo hệ thống (lựa chọn đã lưu ở origin vỏ thì thắng — #1047): gắn trước khi vẽ để không nháy giao diện
initAppearance()

// Nuxt UI (bản Vue) cần vue-router (ULink dùng useRoute / useRouter); vỏ chỉ có một màn nên router chỉ có một đường, giữ trong bộ nhớ.
const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: { render: () => h('span') } }] })
createApp(App).use(router).use(ui).mount('#app')
