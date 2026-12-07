import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount } from '@vue/test-utils'
import { createRouter, createWebHistory } from 'vue-router'
import Workflow from '../Workflow.vue'

// Mock the API module
vi.mock('../../api.js', () => ({
  runWorkflow: vi.fn().mockResolvedValue({
    query: 'test query',
    stages: {
      retriever: {
        status: 'done',
        elapsed_seconds: 1.5,
        output: {
          num_results: 2,
          results: [
            { source: 'doc1.pdf', content: 'Test content 1', score: 0.9 },
            { source: 'doc2.pdf', content: 'Test content 2', score: 0.8 },
          ],
        },
      },
      relevance: { status: 'done', elapsed_seconds: 2.0, output: { sufficient: true } },
      resolver: { status: 'done', elapsed_seconds: 1.8, output: { resolved: true } },
      judges: { status: 'done', elapsed_seconds: 3.5, output: { scores: [0.8, 0.9, 0.85] } },
      result: { status: 'done', elapsed_seconds: 1.2, output: { answer: 'Test answer' } },
      validation: { status: 'done', elapsed_seconds: 1.0, output: { confidence: 0.9 } },
    },
    elapsed_seconds: 11.0,
    success: true,
  }),
  getWorkflowHistory: vi.fn().mockResolvedValue([]),
  getFeatures: vi.fn().mockResolvedValue({ enhanced: false }),
  setFeatures: vi.fn(),
  getModels: vi.fn().mockResolvedValue({
    models: { openai: { 'gpt-4': 'GPT-4' } },
  }),
}))

// Mock router
const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', component: { template: '<div>Home</div>' } },
    { path: '/workflow/:id', component: Workflow, props: true },
  ],
})

describe('Workflow.vue', () => {
  let wrapper

  beforeEach(async () => {
    vi.clearAllMocks()
    await router.push('/workflow/test-db-id')
    await router.isReady()

    wrapper = mount(Workflow, {
      props: { id: 'test-db-id' },
      global: {
        plugins: [router],
        stubs: {
          'n-config-provider': true,
          'n-card': true,
          'n-input': true,
          'n-button': true,
          'n-space': true,
          'n-text': true,
          'n-alert': true,
          'n-divider': true,
          'n-grid': true,
          'n-gi': true,
          'n-form-item': true,
          'n-select': true,
          'n-input-number': true,
          'n-slider': true,
          'n-checkbox': true,
          'n-collapse': true,
          'n-collapse-item': true,
          'n-tag': true,
          'n-spin': true,
          'n-progress': true,
          'n-descriptions': true,
          'n-descriptions-item': true,
        },
      },
    })
  })

  it('renders the workflow page', () => {
    expect(wrapper.exists()).toBe(true)
  })

  it('has a query input (stubbed)', () => {
    // With stubs, we check the template has n-input
    expect(wrapper.html()).toContain('n-input')
  })

  it('has a Run Pipeline button (stubbed)', () => {
    // With stubs, we check the template contains the button text
    expect(wrapper.html()).toContain('Run Pipeline')
  })

  it('has all 7 pipeline steps', () => {
    // Check that the pipeline steps are defined in the component
    const vm = wrapper.vm
    expect(vm.steps).toHaveLength(7)
  })

  it('has correct pipeline step names matching the workflow diagram', () => {
    const vm = wrapper.vm
    const stepNames = vm.steps.map((s) => s.id)

    expect(stepNames).toContain('retriever')
    expect(stepNames).toContain('relevance')
    expect(stepNames).toContain('resolver')
    expect(stepNames).toContain('judges')
    expect(stepNames).toContain('result')
    expect(stepNames).toContain('validation')
  })

  it('Retriever step has correct description', () => {
    const vm = wrapper.vm
    const retriever = vm.steps.find((s) => s.id === 'retriever')

    expect(retriever.name).toBe('Retriever')
    expect(retriever.description).toContain('Planned vector, keyword and codebook searches')
    expect(retriever.description).toContain('continue beyond the first supporting provision')
  })

  it('Judge Agents step indicates 3 parallel agents', () => {
    const vm = wrapper.vm
    const judges = vm.steps.find((s) => s.id === 'judges')

    expect(judges.name).toContain('×3')
    expect(judges.description).toContain('parallel')
  })

  it('starts all steps as pending', () => {
    const vm = wrapper.vm
    vm.steps.forEach((step) => {
      expect(step.status).toBe('pending')
    })
  })

  it('Retriever has default search configuration', () => {
    const vm = wrapper.vm
    expect(vm.searchMethod).toBe('hybrid')
    expect(vm.topK).toBe(5)
    expect(vm.hybridAlpha).toBe(0.5)
    expect(vm.scoreThreshold).toBe(0.0)
  })

  it('has method options for search', () => {
    const vm = wrapper.vm
    const methodValues = vm.methodOptions.map((m) => m.value)

    expect(methodValues).toContain('hybrid')
    expect(methodValues).toContain('vector')
    expect(methodValues).toContain('bm25')
  })

  it('can reset the pipeline', async () => {
    const vm = wrapper.vm

    // Simulate a completed run
    vm.steps[0].status = 'done'
    vm.steps[0].elapsed = 1.5
    vm.hasRun = true

    // Reset
    vm.onReset()

    expect(vm.steps[0].status).toBe('pending')
    expect(vm.steps[0].elapsed).toBeNull()
    expect(vm.hasRun).toBe(false)
  })

  it('can cancel a running pipeline', async () => {
    const vm = wrapper.vm

    vm.running = true
    vm.onCancel()

    expect(vm.cancelled).toBe(true)
  })
})
