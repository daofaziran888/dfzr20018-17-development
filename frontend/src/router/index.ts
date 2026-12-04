import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'
import PesticideBatchView from '@/views/PesticideBatchView.vue'
import HarvestCheckView from '@/views/HarvestCheckView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    // 施药批签专用工作台：多选批量更正、批签回执、补报复核与重投
    { path: '/pesticide-batch', name: 'pesticide-batch', component: PesticideBatchView },
    // 采收开工核对：按批签回执同时核对实际地块与施药间隔
    { path: '/harvest-check', name: 'harvest-check', component: HarvestCheckView },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
