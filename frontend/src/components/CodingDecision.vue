<template>
  <section class="coding-decision" :aria-label="title || 'Coding result'">
    <p v-if="title" class="decision-title">{{ title }}</p>
    <div class="decision-header">
      <strong class="decision-code">{{ code === null ? nullLabel : `Code ${code}` }}<span v-if="label"> · {{ label }}</span></strong>
      <span v-if="!judge" class="review-state" :class="review">{{ reviewLabel }}</span>
    </div>
    <div class="decision-reason">
      <span class="reason-label">Reasoning</span>
      <p>{{ visibleReason || 'No reasoning provided.' }}</p>
      <button v-if="reason.length > 360" type="button" class="reason-toggle" :aria-expanded="expanded" @click="expanded = !expanded">
        {{ expanded ? 'Collapse reasoning' : 'Expand full reasoning' }}
      </button>
    </div>
    <div v-if="judge" class="decision-reason judge-references">
      <span class="reason-label">References</span>
      <p v-if="!references.length">No references provided.</p>
      <div v-for="(reference, index) in references" :key="index">
        <p v-if="reference.label"><strong>{{ reference.label }}</strong></p>
        <p v-if="reference.text">{{ reference.text }}</p>
      </div>
    </div>
    <div v-if="judge" class="decision-reason judge-uncertainties">
      <span class="reason-label">Specific uncertainties</span>
      <p v-if="!uncertainties.length">No specific uncertainties provided.</p>
      <p v-for="(uncertainty, index) in uncertainties" :key="index">{{ uncertainty }}</p>
    </div>
    <div v-if="!judge && materials.length" class="decision-reason material-details">
      <span class="reason-label">Required additional material</span>
      <div v-for="(material, index) in materials" :key="index">
        <p><strong>{{ material.missing_material }}</strong></p>
        <p>{{ material.why_material }}</p>
        <p v-if="material.locator || material.search_query || material.target_node_id || material.scope_id">Location to check: {{ material.locator || material.search_query || material.target_node_id || material.scope_id }}</p>
      </div>
    </div>
    <div v-if="!judge && messages.length" class="decision-reason review-details">
      <span class="reason-label">Review comments (Result code unchanged)</span>
      <p v-for="(message, index) in messages" :key="index">{{ message }}</p>
    </div>
  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { diagnosticText } from '../utils/diagnosticPresentation.js'
import { decisionCode, decisionReason, reviewState, nullDecisionLabel, reviewMessages, requiredMaterials } from '../utils/resultPresentation.js'
import { judgeUncertainties, judgeReferences } from '../utils/judgePresentation.js'

const props = defineProps({ result: { type: Object, default: () => ({}) }, scheme: { type: Array, default: () => [] }, title: String, judge: Boolean })
const uncertainties = computed(() => props.judge ? judgeUncertainties(props.result).map(diagnosticText) : [])
const references = computed(() => props.judge ? judgeReferences(props.result) : [])
const code = computed(() => decisionCode(props.result))
const nullLabel = computed(() => nullDecisionLabel(props.result))
const messages = computed(() => reviewMessages(props.result).map(diagnosticText))
const materials = computed(() => requiredMaterials(props.result))
const reason = computed(() => diagnosticText(decisionReason(props.result)))
const label = computed(() => code.value === null ? '' : props.result.assigned_label
  || props.scheme.find(option => String(option.code) === String(code.value))?.label || '')
const review = computed(() => reviewState(props.result))
const reviewLabel = computed(() => ({ required: 'Human review required', clear: props.result.post_review ? 'Trusted' : 'No human review required', incomplete: 'Verification incomplete', unknown: 'Review status unavailable' })[review.value])
const expanded = ref(false)
const visibleReason = computed(() => expanded.value || reason.value.length <= 360 ? reason.value : reason.value.slice(0, 360) + '…')
watch(reason, () => { expanded.value = false })
</script>

<style scoped>
.decision-title { margin: 0 0 10px; font-size: 13px; opacity: .7; }
.decision-header { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }
.decision-code { font-size: 16px; overflow-wrap: anywhere; }
.decision-code span { font-size: 13px; font-weight: 400; }
.review-state { padding: 2px 8px; border-radius: 4px; font-size: 12px; background: rgba(128,128,128,.1); }
.review-state.required { color: #b76a00; background: rgba(240,160,32,.13); }
.review-state.clear { color: #168052; background: rgba(24,160,88,.1); }
.decision-reason { margin-top: 12px; }
.reason-label { font-size: 11px; opacity: .6; }
.decision-reason p { margin: 4px 0 0; white-space: pre-wrap; overflow-wrap: anywhere; font-size: 13px; line-height: 1.65; }
.reason-toggle { margin-top: 6px; padding: 2px 0; color: inherit; opacity: .7; border: none; background: none; cursor: pointer; text-decoration: underline; font: inherit; font-size: 12px; }
.reason-toggle:focus-visible { outline: 2px solid currentColor; outline-offset: 3px; }
</style>
