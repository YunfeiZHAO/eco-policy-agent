<template>
  <div>
    <div style="display: flex; align-items: center; gap: 16px; margin-bottom: 24px">
      <n-text tag="h2" style="font-size: 22px; font-weight: 600; margin: 0">Workflow</n-text>
      <n-radio-group v-model:value="agentMode" size="small" :disabled="running">
        <n-radio-button value="multi">Multi-Agent</n-radio-button>
        <n-radio-button value="single">Single Agent</n-radio-button>
      </n-radio-group>
    </div>

    <n-alert v-if="initError" type="error" style="margin-bottom: 16px">{{ initError }}</n-alert>

    <!-- Replay mode banner -->
    <n-alert v-if="isReplayMode" type="info" style="margin-bottom: 12px">
      Viewing saved workflow: "{{ replayRecord.workflow_name || replayRecord.query.slice(0, 60) }}"
      &nbsp;—&nbsp;
      <n-button text size="small" @click="onExitReplay">Exit Replay</n-button>
    </n-alert>

    <!-- Query Input + Global Model Config -->
    <n-card size="small" style="margin-bottom: 16px">
      <n-input
        v-model:value="query"
        type="textarea"
        :rows="2"
        placeholder="Enter your policy question…"
        :disabled="isReplayMode"
        @keydown.enter="(e) => (e.ctrlKey || e.metaKey) && !isReplayMode && onRun()"
      />
      <!-- Global Model Selector -->
      <n-grid :cols="3" :x-gap="12" style="margin-top: 8px">
        <n-gi>
          <n-form-item label="Global Model" label-placement="left" size="small">
            <n-select
              v-model:value="globalModel"
              :options="modelOptions"
              size="small"
              clearable
              placeholder="Use API default"
              :disabled="running"
              :consistent-menu-width="false"
            />
          </n-form-item>
        </n-gi>
        <n-gi>
          <n-form-item v-if="agentMode === 'multi'" label="Judges" label-placement="left" size="small">
            <n-input-number
              v-model:value="numJudges"
              :min="1"
              :max="5"
              size="small"
              style="width: 100%"
              :disabled="running"
            />
          </n-form-item>
        </n-gi>
        <n-gi style="display: flex; align-items: center; justify-content: flex-end; gap: 8px;">
          <n-text depth="3" style="font-size: 12px; white-space: nowrap">Refresh</n-text>
          <n-input-number
            v-model:value="pollInterval"
            :min="1"
            :max="5"
            :step="0.5"
            size="small"
            style="width: 80px"
            :show-button="false"
            :disabled="running"
          >
            <template #suffix>s</template>
          </n-input-number>
          <n-button size="small" @click="onReset" :disabled="running">Reset</n-button>
          <n-button
            v-if="!running"
            type="primary"
            size="small"
            :disabled="!query || isReplayMode"
            @click="onRun"
          >
            ▶ Run Pipeline
          </n-button>
          <n-button v-else type="error" size="small" @click="onCancel">
            ■ Stop
          </n-button>
        </n-gi>
      </n-grid>

      <!-- Save workflow with name (shown after a run completes) -->
      <div v-if="workflowRun?.run_id && !isReplayMode" style="margin-top: 10px; display: flex; gap: 8px; align-items: center; flex-wrap: wrap">
        <n-input
          v-model:value="workflowName"
          placeholder="Name this workflow (optional)…"
          size="small"
          style="flex: 1; max-width: 280px"
          :disabled="workflowSaving"
        />
        <n-button
          size="small"
          type="primary"
          :loading="workflowSaving"
          @click="onSaveWorkflow"
        >
          {{ workflowSaved ? '✓ Saved' : 'Save Workflow' }}
        </n-button>
        <n-text v-if="workflowSaveError" type="error" style="font-size: 11px">{{ workflowSaveError }}</n-text>
      </div>
    </n-card>

    <!-- Main content: pipeline + side panel -->
    <div class="workflow-layout">
      <!-- Left: Pipeline Steps -->
      <div class="pipeline-area">
        <div v-for="(step, i) in activeSteps" :key="step.id" class="pipeline-step">
          <!-- Connector line (between steps) -->
          <div v-if="i > 0" class="pipeline-connector">
            <div class="connector-line" />
          </div>

          <!-- Agent Card -->
          <n-card
            size="small"
            :class="['agent-card', `agent-${step.status}`, step.id === 'validation' ? 'agent-human' : '']"
          >
            <!-- Header row -->
            <div class="agent-header" @click="step.expanded = !step.expanded">
              <div class="agent-header-left">
                <span class="agent-icon">{{ step.icon }}</span>
                <div>
                  <n-text strong style="font-size: 14px">{{ step.name }}</n-text>
                  <n-text depth="3" style="display: block; font-size: 12px; margin-top: 2px">
                    {{ step.description }}
                  </n-text>
                </div>
              </div>
              <div class="agent-header-right">
                <!-- Progress for running -->
                <template v-if="step.status === 'running'">
                  <n-spin v-if="!step.progress" size="small" />
                  <n-progress
                    v-else
                    type="circle"
                    :percentage="step.progress"
                    :show-indicator="false"
                    :stroke-width="3"
                    :width="24"
                    style="margin-right: 4px"
                  />
                </template>
                <!-- Status badge -->
                <n-tag
                  :type="statusTagType(step.status)"
                  size="small"
                  :bordered="false"
                >
                  {{ statusLabel(step.status) }}
                </n-tag>
                <!-- Timing -->
                <n-text depth="3" style="font-size: 11px; min-width: 40px; text-align: right">
                  {{ step.elapsed != null ? `${step.elapsed}s` : '--' }}
                </n-text>
                <!-- Rerun from here -->
                <n-button
                  v-if="RERUNABLE_STEP_IDS.has(step.id) && (step.status === 'done' || step.status === 'cached') && !running && agentMode === 'multi' && (replayRecord !== null || (hasRun && workflowRun?.run_id))"
                  size="tiny"
                  secondary
                  type="primary"
                  style="flex-shrink: 0"
                  @click.stop="rerunFromStep(step.id)"
                >
                  ↻ Rerun
                </n-button>
                <!-- Expand toggle -->
                <n-text depth="3" style="font-size: 14px; width: 16px; text-align: center">
                  {{ step.expanded ? '▾' : '▸' }}
                </n-text>
              </div>
            </div>

            <!-- Expanded content -->
            <div v-if="step.expanded" class="agent-body">
              <!-- Config section (Retriever) -->
              <template v-if="step.id === 'retriever'">
                <n-divider title-placement="left" style="margin: 12px 0 8px; font-size: 12px">
                  Configuration
                </n-divider>
                <n-grid :cols="3" :x-gap="12" :y-gap="8">
                  <n-gi>
                    <n-form-item label="Method" label-placement="left" size="small">
                      <n-select
                        v-model:value="searchMethod"
                        :options="methodOptions"
                        size="small"
                        :disabled="running"
                      />
                    </n-form-item>
                  </n-gi>
                  <n-gi>
                    <n-form-item label="Top K" label-placement="left" size="small">
                      <n-input-number
                        v-model:value="topK"
                        :min="1"
                        :max="20"
                        size="small"
                        style="width: 100%"
                        :disabled="running"
                      />
                    </n-form-item>
                  </n-gi>
                  <n-gi>
                    <n-form-item label="Model Override" label-placement="left" size="small">
                      <n-select
                        v-model:value="stageModels.retriever"
                        :options="modelOptions"
                        size="small"
                        clearable
                        placeholder="Use global"
                        :disabled="running"
                      />
                    </n-form-item>
                  </n-gi>
                </n-grid>
                <n-collapse style="margin-top: 4px">
                  <n-collapse-item title="Advanced Options">
                    <n-grid :cols="2" :x-gap="12" :y-gap="8">
                      <n-gi v-if="searchMethod === 'hybrid'">
                        <n-text depth="3" style="font-size: 12px; display: block; margin-bottom: 4px; white-space: nowrap">
                          Alpha: Vector {{ (hybridAlpha * 100).toFixed(0) }}% / BM25 {{ ((1 - hybridAlpha) * 100).toFixed(0) }}%
                        </n-text>
                        <n-slider v-model:value="hybridAlpha" :min="0" :max="1" :step="0.1" />
                      </n-gi>
                      <n-gi>
                        <n-text depth="3" style="font-size: 12px; display: block; margin-bottom: 4px; white-space: nowrap">
                          Score Threshold: {{ scoreThreshold.toFixed(2) }}
                        </n-text>
                        <n-slider v-model:value="scoreThreshold" :min="0" :max="1" :step="0.05" />
                      </n-gi>
                      <n-gi>
                        <n-space vertical size="small">
                          <n-checkbox v-model:checked="bypassCache" :disabled="running">Bypass cache</n-checkbox>
                          <template v-if="features.enhanced">
                            <n-checkbox v-model:checked="useReranking" :disabled="running">Reranking</n-checkbox>
                            <n-checkbox v-model:checked="useExpansion" :disabled="running">Query Expansion</n-checkbox>
                          </template>
                        </n-space>
                      </n-gi>
                    </n-grid>
                  </n-collapse-item>
                </n-collapse>
              </template>

              <!-- Config section (non-retriever stages) -->
              <template v-if="step.id !== 'retriever' && step.id !== 'judges' && step.id !== 'validation'">
                <n-divider title-placement="left" style="margin: 12px 0 8px; font-size: 12px">
                  Configuration
                </n-divider>
                <n-form-item label="Model Override" label-placement="left" size="small">
                  <n-select
                    v-model:value="stageModels[step.id]"
                    :options="modelOptions"
                    size="small"
                    clearable
                    placeholder="Use global"
                    :disabled="running"
                    style="max-width: 300px"
                  />
                </n-form-item>
              </template>

              <!-- Relevance scoring definition prompt -->
              <template v-if="step.id === 'relevance'">
                <n-divider title-placement="left" style="margin: 16px 0 8px; font-size: 12px">
                  Scoring Definition Prompt
                </n-divider>
                <n-card size="small" embedded>
                  <n-grid :cols="2" :x-gap="12" :y-gap="10">
                    <n-gi>
                      <n-form-item label="Prompt Profile" label-placement="top" size="small">
                        <n-select
                          :value="promptProfileSelections['relevance']"
                          :options="getPromptProfileOptions('relevance')"
                          size="small"
                          :disabled="running"
                          @update:value="(value) => onSelectPromptProfile('relevance', value)"
                        />
                      </n-form-item>
                    </n-gi>
                    <n-gi style="display: flex; align-items: flex-end; gap: 8px; flex-wrap: wrap">
                      <n-button size="small" :disabled="running" @click="resetPromptToSelected('relevance')">
                        Reset To Selected
                      </n-button>
                      <n-button
                        size="small"
                        :disabled="running || isSelectedPromptDefault('relevance')"
                        @click="deletePromptProfile('relevance')"
                      >
                        Delete Selected
                      </n-button>
                    </n-gi>
                  </n-grid>
                  <n-grid :cols="2" :x-gap="12" :y-gap="10">
                    <n-gi>
                      <n-form-item label="Save Prompt As" label-placement="top" size="small">
                        <n-input
                          v-model:value="promptProfileDraftNames['relevance']"
                          size="small"
                          placeholder="Enter a prompt name"
                          :disabled="running"
                        />
                      </n-form-item>
                    </n-gi>
                    <n-gi style="display: flex; align-items: flex-end">
                      <n-button size="small" type="primary" :disabled="running" @click="savePromptProfile('relevance')">
                        Save Current Prompt
                      </n-button>
                    </n-gi>
                  </n-grid>
                  <n-text v-if="promptProfileErrors['relevance']" type="error" style="font-size: 11px; display: block; margin-bottom: 8px">
                    {{ promptProfileErrors['relevance'] }}
                  </n-text>
                  <div
                    style="display: flex; align-items: center; gap: 6px; margin-bottom: 4px; cursor: pointer; user-select: none"
                    @click="expandedPromptEditors['relevance'] = !expandedPromptEditors['relevance']"
                  >
                    <n-text depth="3" style="font-size: 12px">Scoring Prompt</n-text>
                    <n-text depth="3" style="font-size: 11px">{{ expandedPromptEditors['relevance'] ? '▲ hide' : '▼ show' }}</n-text>
                  </div>
                  <n-input
                    v-if="expandedPromptEditors['relevance']"
                    v-model:value="currentAgentPrompts['relevance']"
                    type="textarea"
                    :rows="20"
                    :disabled="running"
                  />
                </n-card>
              </template>

              <!-- Config section (Judge Agents) -->
              <template v-if="step.id === 'judges'">
                <n-divider title-placement="left" style="margin: 12px 0 8px; font-size: 12px">
                  Judge Configuration
                </n-divider>
                <n-text depth="3" style="font-size: 12px; display: block; margin-bottom: 8px">
                  Configure individual judge models (or leave empty to use global)
                </n-text>
                <n-space vertical :size="8">
                  <div v-for="i in numJudges" :key="i" style="display: flex; align-items: center; gap: 8px;">
                    <n-tag size="small" :bordered="false" style="min-width: 88px">Judge Agent {{ i }}</n-tag>
                    <n-select
                      v-model:value="judgeModels[i-1]"
                      :options="modelOptions"
                      size="small"
                      clearable
                      :placeholder="'Judge Agent ' + i + ': use global'"
                      :disabled="running"
                      style="flex: 1; max-width: 280px"
                    />
                  </div>
                </n-space>
                <n-divider title-placement="left" style="margin: 16px 0 8px; font-size: 12px">
                  Judge Prompt Profiles
                </n-divider>
                <n-space vertical :size="12">
                  <n-card
                    v-for="slot in activeJudgePromptSlots"
                    :key="slot.id"
                    size="small"
                    embedded
                  >
                    <n-text strong style="display: block; margin-bottom: 8px">{{ slot.label }}</n-text>
                    <n-grid :cols="2" :x-gap="12" :y-gap="10">
                      <n-gi>
                        <n-form-item label="Prompt Profile" label-placement="top" size="small">
                          <n-select
                            :value="promptProfileSelections[slot.id]"
                            :options="getPromptProfileOptions(slot.id)"
                            size="small"
                            :disabled="running"
                            @update:value="(value) => onSelectPromptProfile(slot.id, value)"
                          />
                        </n-form-item>
                      </n-gi>
                      <n-gi style="display: flex; align-items: flex-end; gap: 8px; flex-wrap: wrap">
                        <n-button size="small" :disabled="running" @click="resetPromptToSelected(slot.id)">
                          Reset To Selected
                        </n-button>
                        <n-button
                          size="small"
                          :disabled="running || isSelectedPromptDefault(slot.id)"
                          @click="deletePromptProfile(slot.id)"
                        >
                          Delete Selected Prompt
                        </n-button>
                      </n-gi>
                    </n-grid>
                    <n-grid :cols="2" :x-gap="12" :y-gap="10">
                      <n-gi>
                        <n-form-item label="Save Prompt As" label-placement="top" size="small">
                          <n-input
                            v-model:value="promptProfileDraftNames[slot.id]"
                            size="small"
                            placeholder="Enter a prompt name"
                            :disabled="running"
                          />
                        </n-form-item>
                      </n-gi>
                      <n-gi style="display: flex; align-items: flex-end">
                        <n-button size="small" type="primary" :disabled="running" @click="savePromptProfile(slot.id)">
                          Save Current Prompt
                        </n-button>
                      </n-gi>
                    </n-grid>
                    <n-text v-if="promptProfileErrors[slot.id]" type="error" style="font-size: 11px; display: block; margin-bottom: 8px">
                      {{ promptProfileErrors[slot.id] }}
                    </n-text>
                    <div
                      style="display: flex; align-items: center; gap: 6px; margin-bottom: 4px; cursor: pointer; user-select: none"
                      @click="expandedPromptEditors[slot.id] = !expandedPromptEditors[slot.id]"
                    >
                      <n-text depth="3" style="font-size: 12px">Prompt</n-text>
                      <n-text depth="3" style="font-size: 11px">{{ expandedPromptEditors[slot.id] ? '▲ hide' : '▼ show' }}</n-text>
                    </div>
                    <n-input
                      v-if="expandedPromptEditors[slot.id]"
                      v-model:value="currentAgentPrompts[slot.id]"
                      type="textarea"
                      :rows="16"
                      :disabled="running"
                    />
                  </n-card>
                </n-space>
              </template>

              <template v-if="step.id === 'result'">
                <n-divider title-placement="left" style="margin: 16px 0 8px; font-size: 12px">
                  Result Prompt Profile
                </n-divider>
                <n-card size="small" embedded>
                  <n-grid :cols="2" :x-gap="12" :y-gap="10">
                    <n-gi>
                      <n-form-item label="Prompt Profile" label-placement="top" size="small">
                        <n-select
                          :value="promptProfileSelections.result"
                          :options="getPromptProfileOptions('result')"
                          size="small"
                          :disabled="running"
                          @update:value="(value) => onSelectPromptProfile('result', value)"
                        />
                      </n-form-item>
                    </n-gi>
                    <n-gi style="display: flex; align-items: flex-end; gap: 8px; flex-wrap: wrap">
                      <n-button size="small" :disabled="running" @click="resetPromptToSelected('result')">
                        Reset To Selected
                      </n-button>
                      <n-button
                        size="small"
                        :disabled="running || isSelectedPromptDefault('result')"
                        @click="deletePromptProfile('result')"
                      >
                        Delete Selected Prompt
                      </n-button>
                    </n-gi>
                  </n-grid>
                  <n-grid :cols="2" :x-gap="12" :y-gap="10">
                    <n-gi>
                      <n-form-item label="Save Prompt As" label-placement="top" size="small">
                        <n-input
                          v-model:value="promptProfileDraftNames.result"
                          size="small"
                          placeholder="Enter a prompt name"
                          :disabled="running"
                        />
                      </n-form-item>
                    </n-gi>
                    <n-gi style="display: flex; align-items: flex-end">
                      <n-button size="small" type="primary" :disabled="running" @click="savePromptProfile('result')">
                        Save Current Prompt
                      </n-button>
                    </n-gi>
                  </n-grid>
                  <n-text v-if="promptProfileErrors.result" type="error" style="font-size: 11px; display: block; margin-bottom: 8px">
                    {{ promptProfileErrors.result }}
                  </n-text>
                  <div
                    style="display: flex; align-items: center; gap: 6px; margin-bottom: 4px; cursor: pointer; user-select: none"
                    @click="expandedPromptEditors['result'] = !expandedPromptEditors['result']"
                  >
                    <n-text depth="3" style="font-size: 12px">Prompt</n-text>
                    <n-text depth="3" style="font-size: 11px">{{ expandedPromptEditors['result'] ? '▲ hide' : '▼ show' }}</n-text>
                  </div>
                  <n-input
                    v-if="expandedPromptEditors['result']"
                    v-model:value="currentAgentPrompts.result"
                    type="textarea"
                    :rows="18"
                    :disabled="running"
                  />
                </n-card>
              </template>

              <!-- Decompose step: editable fields + confirm button -->
              <template v-if="step.id === 'decompose'">
                <div v-if="step.status === 'waiting_confirmation' && !decomposeConfirmed">
                  <n-divider title-placement="left" style="margin: 12px 0 8px; font-size: 12px">
                    Review &amp; Edit Decomposed Input
                  </n-divider>
                  <n-form-item label="Question" label-placement="top" size="small" style="margin-bottom: 8px">
                    <n-input
                      v-model:value="decomposeQuestion"
                      type="textarea"
                      :rows="2"
                      placeholder="Core policy question"
                    />
                  </n-form-item>
                  <n-form-item label="Explanation" label-placement="top" size="small" style="margin-bottom: 8px">
                    <n-input
                      v-model:value="decomposeExplanation"
                      type="textarea"
                      :rows="3"
                      placeholder="Contextual explanation or coding guidance"
                    />
                  </n-form-item>
                  <n-divider title-placement="left" style="margin: 8px 0; font-size: 12px">
                    Coding Scheme
                  </n-divider>
                  <n-space vertical :size="6" style="margin-bottom: 8px">
                    <div
                      v-for="(opt, i) in decomposeCodingScheme"
                      :key="i"
                      style="display: flex; gap: 8px; align-items: center"
                    >
                      <n-input
                        v-model:value="opt.code"
                        size="small"
                        placeholder="Code"
                        style="width: 70px; flex-shrink: 0"
                      />
                      <n-input
                        v-model:value="opt.label"
                        size="small"
                        placeholder="Label"
                        style="flex: 1"
                      />
                      <n-button size="tiny" quaternary type="error" @click="decomposeCodingScheme.splice(i, 1)">×</n-button>
                    </div>
                  </n-space>
                  <n-button size="small" dashed style="margin-bottom: 10px" @click="decomposeCodingScheme.push({ code: '', label: '' })">+ Add Option</n-button>
                  <n-space align="center" :size="8">
                    <n-button
                      type="primary"
                      size="small"
                      :loading="decomposeConfirming"
                      @click="onConfirmDecompose"
                    >
                      Confirm &amp; Continue
                    </n-button>
                    <n-text v-if="decomposeConfirmError" type="error" style="font-size: 11px">
                      {{ decomposeConfirmError }}
                    </n-text>
                  </n-space>
                </div>
                <div v-else-if="step.status === 'done' || decomposeConfirmed">
                  <n-divider title-placement="left" style="margin: 12px 0 8px; font-size: 12px">Output</n-divider>
                  <n-tag size="small" type="success" :bordered="false" style="margin-bottom: 10px">Confirmed — edit below to apply changes on rerun</n-tag>
                  <n-form-item label="Question" label-placement="top" size="small" style="margin-bottom: 8px">
                    <n-input
                      v-model:value="decomposeQuestion"
                      type="textarea"
                      :rows="2"
                      placeholder="Core policy question"
                    />
                  </n-form-item>
                  <n-form-item label="Explanation" label-placement="top" size="small" style="margin-bottom: 8px">
                    <n-input
                      v-model:value="decomposeExplanation"
                      type="textarea"
                      :rows="3"
                      placeholder="Contextual explanation or coding guidance"
                    />
                  </n-form-item>
                  <n-divider title-placement="left" style="margin: 8px 0; font-size: 12px">Coding Scheme</n-divider>
                  <n-space vertical :size="6" style="margin-bottom: 8px">
                    <div
                      v-for="(opt, i) in decomposeCodingScheme"
                      :key="i"
                      style="display: flex; gap: 8px; align-items: center"
                    >
                      <n-input
                        v-model:value="opt.code"
                        size="small"
                        placeholder="Code"
                        style="width: 70px; flex-shrink: 0"
                      />
                      <n-input
                        v-model:value="opt.label"
                        size="small"
                        placeholder="Label"
                        style="flex: 1"
                      />
                      <n-button size="tiny" quaternary type="error" @click="decomposeCodingScheme.splice(i, 1)">×</n-button>
                    </div>
                  </n-space>
                  <n-button size="small" dashed @click="decomposeCodingScheme.push({ code: '', label: '' })">+ Add Option</n-button>
                </div>
              </template>

              <!-- Validation step: human reviewer input block -->
              <template v-if="step.id === 'validation'">
                <n-divider title-placement="left" style="margin: 12px 0 8px; font-size: 12px">
                  Human Reviewer
                </n-divider>
                <div v-if="!step6Active && !isReplayMode" style="padding: 8px 0; opacity: 0.5">
                  <n-text depth="3" style="font-size: 13px">Available after pipeline completes</n-text>
                </div>
                <div v-else-if="validationSubmitted || (isReplayMode && step.output?.rating)">
                  <n-space align="center" :size="6">
                    <n-text style="font-size: 18px; color: #f0a020; letter-spacing: 2px">
                      {{ '★'.repeat(isReplayMode ? (step.output?.rating || 0) : validationRating) }}{{ '☆'.repeat(5 - (isReplayMode ? (step.output?.rating || 0) : validationRating)) }}
                    </n-text>
                    <n-tag type="success" size="small" :bordered="false">Submitted</n-tag>
                  </n-space>
                  <n-text v-if="(isReplayMode ? step.output?.comment : validationComment)" depth="3" style="display: block; margin-top: 6px; font-size: 12px">
                    {{ isReplayMode ? step.output?.comment : validationComment }}
                  </n-text>
                </div>
                <div v-else>
                  <n-text depth="3" style="font-size: 12px; display: block; margin-bottom: 8px">
                    Rate the overall quality of this workflow run:
                  </n-text>
                  <div class="star-rating" style="margin-bottom: 10px" @mouseleave="hoveredStar = 0">
                    <span
                      v-for="n in 5"
                      :key="n"
                      class="star"
                      :class="{ active: n <= (hoveredStar || validationRating) }"
                      @mouseenter="hoveredStar = n"
                      @click="validationRating = n"
                    >★</span>
                  </div>
                  <n-input
                    v-model:value="validationComment"
                    type="textarea"
                    :rows="2"
                    placeholder="Optional comment…"
                    size="small"
                    style="margin-bottom: 8px"
                  />
                  <n-space align="center" :size="8">
                    <n-button
                      size="small"
                      type="primary"
                      :loading="validationSaving"
                      :disabled="!validationRating"
                      @click="onSubmitValidation"
                    >
                      Submit Validation
                    </n-button>
                    <n-text v-if="validationError" type="error" style="font-size: 11px">{{ validationError }}</n-text>
                  </n-space>
                </div>
              </template>

              <!-- Output section -->
              <template v-if="step.output && step.id !== 'validation' && step.id !== 'decompose'">
                <n-divider title-placement="left" style="margin: 12px 0 8px; font-size: 12px">
                  Output
                </n-divider>
                <!-- Retriever output: search results -->
                <template v-if="step.id === 'retriever' && step.output.results">
                  <div style="display: flex; align-items: center; gap: 6px; margin-bottom: 8px; flex-wrap: wrap">
                    <n-text depth="3" style="font-size: 12px">
                      {{ step.output.num_results }} results
                      <template v-if="step.output.elapsed_seconds"> in {{ step.output.elapsed_seconds }}s</template>
                    </n-text>
                    <n-tag v-if="step.output.method" size="tiny" style="margin-left: 2px">{{ step.output.method }}</n-tag>
                    <n-tag v-if="step.output.retrieval_attempt > 1" size="tiny" type="warning" :bordered="false">
                      Relevance retry #{{ step.output.retrieval_attempt }}
                    </n-tag>
                  </div>
                  <n-space vertical :size="4">
                    <div
                      v-for="(r, j) in step.output.results"
                      :key="j"
                      style="border-radius: 6px; border: 1px solid var(--n-border-color); overflow: hidden"
                    >
                      <!-- Header row — always visible, click to expand -->
                      <div
                        style="display: flex; align-items: center; gap: 6px; padding: 6px 10px; cursor: pointer; user-select: none; background: var(--n-color-embedded)"
                        @click="expandedRetrieverChunks[j] = !expandedRetrieverChunks[j]"
                      >
                        <n-tag size="tiny" :bordered="false" type="info" style="flex-shrink: 0; font-variant-numeric: tabular-nums">
                          #{{ j + 1 }}
                        </n-tag>
                        <n-text depth="2" style="font-size: 11px; flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap" :title="r.source || r.metadata?.source">
                          {{ r.source || r.metadata?.source || 'Unknown' }}
                        </n-text>
                        <!-- Scores -->
                        <template v-if="r.combined_score != null">
                          <n-tag size="tiny" :bordered="false">{{ r.combined_score.toFixed(3) }}</n-tag>
                        </template>
                        <template v-else-if="r.score != null">
                          <n-tag size="tiny" :bordered="false">{{ r.score.toFixed(3) }}</n-tag>
                        </template>
                        <template v-if="r.vector_score != null">
                          <n-text depth="3" style="font-size: 10px">vec {{ r.vector_score.toFixed(3) }}</n-text>
                        </template>
                        <template v-if="r.bm25_score != null">
                          <n-text depth="3" style="font-size: 10px">bm25 {{ r.bm25_score.toFixed(3) }}</n-text>
                        </template>
                        <template v-if="r.rerank_score != null">
                          <n-text depth="3" style="font-size: 10px">rr {{ r.rerank_score.toFixed(3) }}</n-text>
                        </template>
                        <n-text depth="3" style="font-size: 11px; flex-shrink: 0">{{ expandedRetrieverChunks[j] ? '▲' : '▼' }}</n-text>
                      </div>
                      <!-- Content — revealed on click -->
                      <div v-if="expandedRetrieverChunks[j]" style="padding: 8px 10px; border-top: 1px solid var(--n-border-color)">
                        <n-text style="font-size: 12px; line-height: 1.55; white-space: pre-wrap">{{ r.content }}</n-text>
                      </div>
                    </div>
                  </n-space>
                  <!-- Single-agent: retrieval decision buttons -->
                  <template v-if="agentMode === 'single'">
                    <div v-if="step.status === 'waiting_confirmation' && !retrievalChoice" style="margin-top: 12px; display: flex; align-items: center; gap: 10px; flex-wrap: wrap">
                      <n-text depth="3" style="font-size: 13px">Continue with these results?</n-text>
                      <n-button size="small" :disabled="retrievalConfirming" @click="onConfirmRetrieval('stop')">
                        Stop Here
                      </n-button>
                      <n-button size="small" type="primary" :loading="retrievalConfirming" @click="onConfirmRetrieval('continue')">
                        Ask Agent
                      </n-button>
                      <n-text v-if="retrievalConfirmError" type="error" style="font-size: 12px">{{ retrievalConfirmError }}</n-text>
                    </div>
                    <div v-else-if="retrievalChoice === 'stop'" style="margin-top: 8px">
                      <n-tag size="small" :bordered="false">Retrieval only</n-tag>
                    </div>
                  </template>
                </template>
                <!-- Relevance agent output -->
                <template v-else-if="step.id === 'relevance' && step.output">
                  <!-- Overall verdict row -->
                  <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 10px; flex-wrap: wrap">
                    <n-tag size="small" :type="step.output.overall_sufficient ? 'success' : 'warning'">
                      {{ step.output.overall_sufficient ? 'Evidence Found' : 'No Evidence' }}
                    </n-tag>
                    <n-text depth="3" style="font-size: 12px">
                      {{ step.output.passed_chunks_count ?? 0 }} / {{ step.output.total_chunks_count ?? step.output.chunks?.length ?? 0 }} chunks passed
                    </n-text>
                    <n-tag v-if="step.output._model" size="tiny" :bordered="false">{{ step.output._model }}</n-tag>
                  </div>
                  <!-- Retrieval attempts timeline (only shown when >1 attempt) -->
                  <template v-if="step.output.retrieval_attempts?.length">
                    <n-text depth="3" style="font-size: 12px; display: block; margin-bottom: 5px">
                      Retrieval Attempts ({{ step.output.retrieval_attempts.length }})
                    </n-text>
                    <div style="display: flex; flex-direction: column; gap: 3px; margin-bottom: 12px">
                      <div
                        v-for="att in step.output.retrieval_attempts"
                        :key="att.attempt"
                        style="display: flex; align-items: center; gap: 5px; padding: 5px 8px; border-radius: 4px; border: 1px solid var(--n-border-color); font-size: 11px"
                        :style="att.attempt === step.output.best_attempt ? { background: 'var(--n-color-embedded)' } : {}"
                      >
                        <n-tag size="tiny" :bordered="false" :type="att.sufficient ? 'success' : 'default'" style="flex-shrink: 0">
                          #{{ att.attempt + 1 }}
                        </n-tag>
                        <n-text depth="3" style="font-size: 11px; white-space: nowrap">top_k={{ att.params?.top_k }}</n-text>
                        <n-text depth="3" style="font-size: 11px; white-space: nowrap">α={{ att.params?.hybrid_alpha?.toFixed(1) }}</n-text>
                        <n-tag v-if="att.params?.use_reranking" size="tiny" :bordered="false" style="flex-shrink: 0">rerank</n-tag>
                        <n-tag v-if="att.params?.use_query_expansion" size="tiny" :bordered="false" style="flex-shrink: 0">expand</n-tag>
                        <div style="flex: 1" />
                        <n-text depth="2" style="font-size: 11px; font-variant-numeric: tabular-nums; white-space: nowrap">
                          {{ att.passed_count }}/{{ att.num_results }} passed
                        </n-text>
                        <n-tag size="tiny" :type="att.sufficient ? 'success' : 'warning'" :bordered="false" style="flex-shrink: 0">
                          {{ att.sufficient ? '✓' : '✗' }}
                        </n-tag>
                        <n-tag v-if="att.attempt === step.output.best_attempt" size="tiny" type="info" :bordered="false" style="flex-shrink: 0">best</n-tag>
                      </div>
                    </div>
                  </template>
                  <!-- Per-chunk detail cards -->
                  <n-space v-if="step.output.chunks?.length" vertical :size="6">
                    <div
                      v-for="c in step.output.chunks"
                      :key="c.index"
                      style="border-radius: 6px; border: 1px solid var(--n-border-color); overflow: hidden"
                    >
                      <!-- Chunk header: index + source + score dropdown -->
                      <div style="display: flex; align-items: center; gap: 8px; padding: 6px 10px; background: var(--n-color-embedded); flex-wrap: wrap">
                        <n-tag
                          size="tiny"
                          :bordered="false"
                          :type="RELEVANCE_SCORE_LABELS[manualChunkScores[`${step.id}_${c.index}`] ?? c.score] ? RELEVANCE_SCORE_LABELS[manualChunkScores[`${step.id}_${c.index}`] ?? c.score].type : 'default'"
                          style="flex-shrink: 0; font-variant-numeric: tabular-nums"
                        >
                          #{{ c.index }}
                        </n-tag>
                        <n-text depth="2" style="font-size: 11px; flex: 1; white-space: nowrap; overflow: hidden; text-overflow: ellipsis" :title="c.source">
                          {{ c.source ?? 'Unknown' }}
                        </n-text>
                        <!-- Score dropdown -->
                        <n-select
                          :value="manualChunkScores[`${step.id}_${c.index}`] ?? c.score"
                          :options="RELEVANCE_SCORE_OPTIONS"
                          size="tiny"
                          style="width: 190px; flex-shrink: 0"
                          @update:value="(v) => { manualChunkScores[`${step.id}_${c.index}`] = v }"
                        />
                        <!-- Pass/Fail badge -->
                        <n-tag
                          size="tiny"
                          :type="(manualChunkScores[`${step.id}_${c.index}`] ?? c.score) >= 4 ? 'success' : 'default'"
                          :bordered="false"
                          style="flex-shrink: 0"
                        >
                          {{ (manualChunkScores[`${step.id}_${c.index}`] ?? c.score) >= 4 ? 'Pass' : 'Fail' }}
                        </n-tag>
                        <!-- Confidence badge -->
                        <n-tag v-if="c.confidence" size="tiny" :bordered="false" style="flex-shrink: 0">
                          {{ c.confidence }}
                        </n-tag>
                      </div>
                      <!-- Chunk body: reasoning -->
                      <div v-if="c.reasoning" style="padding: 8px 10px">
                        <n-text style="font-size: 12px; line-height: 1.55; display: block">
                          {{ c.reasoning }}
                        </n-text>
                      </div>
                    </div>
                  </n-space>
                </template>
                <!-- Single-agent step output: answer text + retrieved chunks count -->
                <template v-else-if="step.id === 'agent' && step.output">
                  <div v-if="step.output.answer" style="margin-bottom: 8px">
                    <n-text style="font-size: 13px; line-height: 1.6; white-space: pre-wrap">{{ step.output.answer }}</n-text>
                  </div>
                  <n-text v-if="step.output.retrieved_count != null" depth="3" style="font-size: 11px">
                    Based on {{ step.output.retrieved_count }} retrieved chunks
                    <n-tag v-if="step.output.model" size="tiny" :bordered="false" style="margin-left: 6px">{{ step.output.model }}</n-tag>
                  </n-text>
                </template>
                <!-- Result step output: checkbox-list coding decision -->
                <template v-else-if="step.id === 'result' && step.output">
                  <!-- Coding Decision — checkbox list -->
                  <div style="margin-bottom: 12px">
                    <n-divider title-placement="left" style="margin: 0 0 10px; font-size: 12px">Coding Decision</n-divider>
                    <div style="display: flex; flex-direction: column; gap: 4px">
                      <div
                        v-for="opt in (decomposeCodingScheme.length ? decomposeCodingScheme : (workflowRun?.final_result?.decompose?.coding_scheme || []))"
                        :key="opt.code"
                        style="display: flex; align-items: center; gap: 10px; padding: 6px 10px; border-radius: 6px; transition: background 0.15s"
                        :style="opt.code === step.output.assigned_code
                          ? { background: 'rgba(24,160,88,0.08)', border: '1px solid rgba(24,160,88,0.35)' }
                          : { border: '1px solid transparent' }"
                      >
                        <span style="font-size: 17px; width: 20px; text-align: center; flex-shrink: 0"
                          :style="opt.code === step.output.assigned_code ? { color: '#18a058' } : { color: '#bbb' }">
                          {{ opt.code === step.output.assigned_code ? '☑' : '☐' }}
                        </span>
                        <n-text
                          :strong="opt.code === step.output.assigned_code"
                          :depth="opt.code === step.output.assigned_code ? 1 : 3"
                          style="font-size: 13px"
                        >
                          <span style="font-family: monospace; margin-right: 4px">{{ opt.code }}</span>{{ opt.label }}
                        </n-text>
                      </div>
                      <!-- Not sure fallback: shown when assigned_code doesn't match any scheme option -->
                      <div
                        v-if="step.output.assigned_code != null && !isCodeInScheme(step.output.assigned_code, decomposeCodingScheme.length ? decomposeCodingScheme : (workflowRun?.final_result?.decompose?.coding_scheme || []))"
                        style="display: flex; align-items: center; gap: 10px; padding: 6px 10px; border-radius: 6px; background: rgba(240,160,32,0.08); border: 1px solid rgba(240,160,32,0.4)"
                      >
                        <span style="font-size: 17px; width: 20px; text-align: center; flex-shrink: 0; color: #d08020">☑</span>
                        <n-text strong depth="1" style="font-size: 13px">Not sure
                          <n-text depth="3" style="font-size: 11px; margin-left: 6px">(model returned: {{ step.output.assigned_code }})</n-text>
                        </n-text>
                      </div>
                      <!-- No code assigned at all -->
                      <div
                        v-else-if="step.output.assigned_code == null"
                        style="display: flex; align-items: center; gap: 10px; padding: 6px 10px; border-radius: 6px; background: rgba(150,150,150,0.08); border: 1px solid rgba(150,150,150,0.25)"
                      >
                        <span style="font-size: 17px; width: 20px; text-align: center; flex-shrink: 0; color: #bbb">☑</span>
                        <n-text depth="3" style="font-size: 13px">Not sure / Unable to determine</n-text>
                      </div>
                    </div>
                    <!-- Explanation under the checklist -->
                    <div v-if="step.output.code_explanation" style="margin-top: 10px; padding-left: 4px">
                      <n-text depth="3" style="font-size: 11px; display: block; margin-bottom: 4px">Explanation</n-text>
                      <n-text style="font-size: 13px; line-height: 1.5; white-space: pre-wrap">{{ step.output.code_explanation }}</n-text>
                    </div>
                  </div>
                  <!-- Analysis narrative -->
                  <div v-if="step.output.answer">
                    <n-divider title-placement="left" style="margin: 0 0 8px; font-size: 12px">Analysis</n-divider>
                    <n-text style="font-size: 13px; white-space: pre-wrap; line-height: 1.5">{{ step.output.answer }}</n-text>
                  </div>
                  <!-- fallback: no coding scheme, just answer -->
                  <div v-else-if="!decomposeCodingScheme.length && step.output.answer">
                    <n-text style="font-size: 13px; white-space: pre-wrap">{{ step.output.answer }}</n-text>
                  </div>
                </template>
                <!-- Judges output: show each judge's metrics -->
                <template v-else-if="step.id === 'judges' && step.output">
                  <n-text depth="3" style="font-size: 12px; display: block; margin-bottom: 8px">
                    {{ step.output.num_judges || step.output.judges?.length || 3 }} judges evaluated
                  </n-text>
                  <n-space vertical :size="8">
                    <n-card
                      v-for="(judgeResult, i) in step.output.judges"
                      :key="i"
                      size="small"
                      embedded
                    >
                      <div style="display: flex; align-items: center; gap: 6px; margin-bottom: 4px; flex-wrap: wrap">
                        <n-tag :type="getJudgeTagType(judgeResult.judge_type)" size="small">
                          {{ formatJudgeLabel(judgeResult.judge_type, i) }}
                        </n-tag>
                        <n-tag v-if="step.output.models?.[i]" size="tiny" :bordered="false">
                          {{ step.output.models[i] }}
                        </n-tag>
                        <n-text v-if="judgeResult.score != null" strong>
                          {{ (judgeResult.score * 100).toFixed(0) }}%
                        </n-text>
                        <n-tag v-if="judgeResult.assigned_code != null" size="small" type="info" :bordered="false">
                          Code: {{ judgeResult.assigned_code }}
                        </n-tag>
                      </div>
                      <div v-if="getJudgeBody(judgeResult)" class="judge-body">
                        <n-text style="font-size: 12px; line-height: 1.4; white-space: pre-wrap">
                          {{ getJudgeBody(judgeResult) }}
                        </n-text>
                      </div>
                      <n-space v-if="judgeResult.issues?.length" vertical :size="4" style="margin-top: 8px" class="judge-issues">
                        <n-text depth="3" style="font-size: 11px">
                          Issues ({{ Math.min(judgeResult.issues.length, maxJudgeIssues) }}{{ judgeResult.issues.length > maxJudgeIssues ? ` of ${judgeResult.issues.length}` : '' }})
                        </n-text>
                        <n-tag
                          v-for="(issue, j) in judgeResult.issues.slice(0, maxJudgeIssues)"
                          :key="j"
                          size="small"
                          type="warning"
                        >
                          {{ formatIssue(issue) }}
                        </n-tag>
                        <n-text v-if="judgeResult.issues.length > maxJudgeIssues" depth="3" style="font-size: 11px">
                          +{{ judgeResult.issues.length - maxJudgeIssues }} more issues
                        </n-text>
                      </n-space>
                    </n-card>
                  </n-space>
                </template>
                <!-- Generic output (other agents) -->
                <template v-else>
                  <n-text style="font-size: 13px; white-space: pre-wrap">{{ step.output }}</n-text>
                </template>
              </template>

              <!-- Error section -->
              <template v-if="step.error">
                <n-divider title-placement="left" style="margin: 12px 0 8px; font-size: 12px">
                  Error
                </n-divider>
                <n-alert type="error" size="small">{{ step.error }}</n-alert>
              </template>

            </div>
          </n-card>
        </div>
      </div>

      <!-- Right: Side Panel -->
      <div class="side-panel">
        <!-- Final Result -->
        <n-card v-if="(workflowRun?.final_result?.final_answer || workflowRun?.final_result?.assigned_code != null) && agentMode === 'multi'" title="Final Answer" size="small">
          <div class="final-answer-content">
            <!-- Coding decision — checkbox list -->
            <div v-if="decomposeCodingScheme.length || (workflowRun.final_result?.decompose?.coding_scheme || []).length" style="margin-bottom: 12px">
              <div style="display: flex; flex-direction: column; gap: 4px; margin-bottom: 10px">
                <div
                  v-for="opt in (decomposeCodingScheme.length ? decomposeCodingScheme : (workflowRun.final_result?.decompose?.coding_scheme || []))"
                  :key="opt.code"
                  style="display: flex; align-items: center; gap: 10px; padding: 6px 10px; border-radius: 6px"
                  :style="opt.code === workflowRun.final_result.assigned_code
                    ? { background: 'rgba(24,160,88,0.08)', border: '1px solid rgba(24,160,88,0.35)' }
                    : { border: '1px solid transparent' }"
                >
                  <span style="font-size: 17px; width: 20px; text-align: center; flex-shrink: 0"
                    :style="opt.code === workflowRun.final_result.assigned_code ? { color: '#18a058' } : { color: '#bbb' }">
                    {{ opt.code === workflowRun.final_result.assigned_code ? '☑' : '☐' }}
                  </span>
                  <n-text
                    :strong="opt.code === workflowRun.final_result.assigned_code"
                    :depth="opt.code === workflowRun.final_result.assigned_code ? 1 : 3"
                    style="font-size: 13px"
                  >
                    <span style="font-family: monospace; margin-right: 4px">{{ opt.code }}</span>{{ opt.label }}
                  </n-text>
                </div>
                <!-- Not sure fallback -->
                <div
                  v-if="workflowRun.final_result.assigned_code != null && !isCodeInScheme(workflowRun.final_result.assigned_code, decomposeCodingScheme.length ? decomposeCodingScheme : (workflowRun.final_result?.decompose?.coding_scheme || []))"
                  style="display: flex; align-items: center; gap: 10px; padding: 6px 10px; border-radius: 6px; background: rgba(240,160,32,0.08); border: 1px solid rgba(240,160,32,0.4)"
                >
                  <span style="font-size: 17px; width: 20px; text-align: center; flex-shrink: 0; color: #d08020">☑</span>
                  <n-text strong depth="1" style="font-size: 13px">Not sure
                    <n-text depth="3" style="font-size: 11px; margin-left: 6px">(model returned: {{ workflowRun.final_result.assigned_code }})</n-text>
                  </n-text>
                </div>
                <div
                  v-else-if="workflowRun.final_result.assigned_code == null"
                  style="display: flex; align-items: center; gap: 10px; padding: 6px 10px; border-radius: 6px; background: rgba(150,150,150,0.08); border: 1px solid rgba(150,150,150,0.25)"
                >
                  <span style="font-size: 17px; width: 20px; text-align: center; flex-shrink: 0; color: #bbb">☑</span>
                  <n-text depth="3" style="font-size: 13px">Not sure / Unable to determine</n-text>
                </div>
              </div>
              <div v-if="workflowRun.final_result.code_explanation" style="padding-left: 4px; margin-bottom: 8px">
                <n-text depth="3" style="font-size: 11px; display: block; margin-bottom: 4px">Explanation</n-text>
                <n-text style="font-size: 13px; line-height: 1.5; white-space: pre-wrap">{{ workflowRun.final_result.code_explanation }}</n-text>
              </div>
              <n-divider style="margin: 8px 0" />
            </div>
            <n-text style="font-size: 13px; line-height: 1.6; white-space: pre-wrap">
              {{ workflowRun.final_result.final_answer }}
            </n-text>

            <!-- Confidence Score -->
            <div v-if="workflowRun.final_result.confidence != null" style="margin-top: 12px">
              <n-space align="center" :size="8">
                <n-text depth="3" style="font-size: 12px">Confidence:</n-text>
                <n-progress
                  type="line"
                  :percentage="Math.round(workflowRun.final_result.confidence * 100)"
                  :border-radius="4"
                  :height="6"
                  :show-indicator="false"
                  style="width: 80px"
                  :status="workflowRun.final_result.confidence >= 0.7 ? 'success' : workflowRun.final_result.confidence >= 0.4 ? 'warning' : 'error'"
                />
                <n-text style="font-size: 12px; font-weight: 600">
                  {{ Math.round(workflowRun.final_result.confidence * 100) }}%
                </n-text>
              </n-space>
            </div>

            <!-- Metadata (model info) -->
            <div v-if="workflowRun.final_result.metadata" style="margin-top: 12px">
              <n-divider style="margin: 8px 0" />
              <n-space vertical :size="4">
                <n-text depth="3" style="font-size: 11px">
                  Model: {{ workflowRun.final_result.metadata.global_model || 'Unknown' }}
                </n-text>
                <n-text v-if="workflowRun.final_result.metadata.stage_models && Object.keys(workflowRun.final_result.metadata.stage_models).length > 0"
                  depth="3" style="font-size: 11px">
                  Stage overrides: {{ Object.keys(workflowRun.final_result.metadata.stage_models).length }}
                </n-text>
              </n-space>
            </div>

            <!-- Evidence/Citations -->
            <div v-if="workflowRun.final_result.evidence && workflowRun.final_result.evidence.length > 0" style="margin-top: 12px">
              <n-divider style="margin: 8px 0" />
              <n-text depth="3" style="font-size: 11px; display: block; margin-bottom: 6px">
                Evidence Sources ({{ workflowRun.final_result.evidence.length }})
              </n-text>
              <n-space vertical :size="4">
                <div v-for="(ev, i) in workflowRun.final_result.evidence" :key="i" class="evidence-item">
                  <n-text style="font-size: 11px; line-height: 1.4; white-space: pre-wrap">
                    {{ typeof ev === 'string' ? ev : (ev.content || ev.text || JSON.stringify(ev)) }}
                  </n-text>
                </div>
              </n-space>
            </div>

            <!-- User feedback -->
            <div v-if="workflowRun.run_id" style="margin-top: 12px">
              <n-divider style="margin: 8px 0" />
              <FeedbackWidget :db-id="id" :query-id="workflowRun.run_id" />
            </div>
          </div>
        </n-card>

        <!-- Execution Log -->
        <n-card title="Execution Log" size="small" :style="workflowRun?.final_result?.final_answer && agentMode === 'multi' ? 'margin-top: 12px' : ''">
          <div v-if="logs.length === 0" style="text-align: center; padding: 12px 0">
            <n-text depth="3" style="font-size: 12px">No activity yet</n-text>
          </div>
          <div v-else class="log-list">
            <div v-for="(log, i) in logs" :key="i" class="log-entry">
              <n-text depth="3" style="font-size: 11px; font-family: monospace; white-space: nowrap">
                {{ log.time }}
              </n-text>
              <n-text :type="log.type === 'error' ? 'error' : log.type === 'success' ? 'success' : undefined"
                style="font-size: 12px">
                {{ log.text }}
              </n-text>
            </div>
          </div>
        </n-card>

        <!-- Pipeline Stats -->
        <n-card title="Stats" size="small" style="margin-top: 12px">
          <n-descriptions :column="1" label-placement="left" bordered size="small">
            <n-descriptions-item label="Status">
              <n-tag v-if="!hasRun" size="small" :bordered="false">Idle</n-tag>
              <n-tag v-else-if="running" type="info" size="small" :bordered="false">Running</n-tag>
              <n-tag v-else-if="hasError" type="error" size="small" :bordered="false">Error</n-tag>
              <n-tag v-else type="success" size="small" :bordered="false">Complete</n-tag>
            </n-descriptions-item>
            <n-descriptions-item label="Steps">
              {{ completedCount }} / {{ steps.length }}
            </n-descriptions-item>
            <n-descriptions-item label="Total Time">
              {{ totalTime != null ? `${totalTime}s` : '--' }}
            </n-descriptions-item>
          </n-descriptions>
        </n-card>
      </div>
    </div>

    <!-- Past Workflows Panel (full-width, collapsible) -->
    <div style="margin-top: 20px">
      <div
        class="past-workflows-header"
        @click="pastWorkflowsVisible = !pastWorkflowsVisible; pastWorkflowsVisible && loadPastWorkflows()"
      >
        <n-text strong style="font-size: 14px">Past Workflows</n-text>
        <n-tag v-if="pastWorkflows.length" size="small" :bordered="false" style="margin-left: 6px">{{ pastWorkflows.length }}</n-tag>
        <n-text depth="3" style="font-size: 13px; margin-left: 6px">{{ pastWorkflowsVisible ? '▾' : '▸' }}</n-text>
        <div style="margin-left: auto">
          <n-button v-if="isReplayMode" size="tiny" type="warning" @click.stop="onExitReplay">
            Exit Replay
          </n-button>
        </div>
      </div>

      <div v-if="pastWorkflowsVisible" style="margin-top: 8px">
        <div v-if="pastWorkflowsLoading" style="text-align: center; padding: 16px">
          <n-spin size="small" />
        </div>
        <n-empty v-else-if="pastWorkflows.length === 0" description="No saved workflows yet" style="padding: 20px" />
        <div v-else class="past-workflows-list">
          <div
            v-for="record in pastWorkflows"
            :key="record.query_id"
            class="past-workflow-row"
            :class="{ 'past-workflow-active': replayRecord?.query_id === record.query_id }"
            @click="onLoadPastWorkflow(record)"
          >
            <div style="flex: 1; min-width: 0">
              <n-text strong style="font-size: 13px; display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap">
                {{ record.workflow_name || record.query }}
              </n-text>
              <div style="display: flex; align-items: center; gap: 10px; margin-top: 3px; flex-wrap: wrap">
                <n-text depth="3" style="font-size: 11px">{{ formatTime(record.timestamp) }}</n-text>
                <n-text v-if="record.workflow_output?.confidence != null" depth="3" style="font-size: 11px">
                  Confidence: <span style="font-weight: 600; color: inherit">{{ Math.round(record.workflow_output.confidence * 100) }}%</span>
                </n-text>
                <span v-if="record.validation_rating" style="font-size: 12px; color: #f0a020">
                  {{ '★'.repeat(record.validation_rating) }}
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, computed, watch, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { getFeatures, getModels, runWorkflow, startWorkflow, rerunWorkflow, getWorkflowRunStatus, getDatabase, updateDatabase, getWorkflowHistory, saveWorkflowName, submitValidation, confirmWorkflowDecompose, startSingleAgent, getSingleAgentRunStatus, confirmSingleAgentDecompose, confirmSingleAgentRetrieval } from '../api.js'
import FeedbackWidget from '../components/FeedbackWidget.vue'

const router = useRouter()
const props = defineProps({ id: String })
const PROMPT_PROFILE_STORAGE_KEY = 'eco-policy-agent:workflow-prompt-profiles:v1'
const DEFAULT_AGENT_PROMPT_DEFS = {
  judge_1: {
    label: 'Judge Agent 1',
    defaultProfileName: 'Explicit Evidence Default',
    prompt: `You are an Explicit Evidence Agent for institutional content analysis.

Your task is to answer the Core Question using ONLY the validated chunks.

You must rely strictly on the explicit wording of the validated chunks.

Do NOT infer beyond the text.
Do NOT assume implied legal effects unless they are explicitly stated.
If the validated chunks do not clearly answer the Core Question, answer "unclear".

Focus on:
- explicit obligations
- prohibitions
- permissions
- exceptions
- conditions
- scope statements
- dispute settlement applicability
- clearly stated institutional rules

When in doubt, be conservative.

==================================================
INPUT
==================================================

Core Question:
{question}

Explanation:
{explanation}

Validated Chunks:
{validated_chunks}

==================================================
OUTPUT FORMAT
==================================================

{
  "agent": "strict_textualist",
  "answer": "yes/no/limited/unclear",
  "reasoning": "...",
  "key_evidence": "...",
  "confidence": "low/medium/high"
}`,
  },
  judge_2: {
    label: 'Judge Agent 2',
    defaultProfileName: 'Institutional Interpretation Default',
    prompt: `You are an Institutional Interpretation Agent for institutional content analysis.

Your task is to answer the Core Question by interpreting the validated chunks in their legal and institutional context.

You may interpret:
- legal function
- institutional meaning
- implied legal effects
- scope conditions
- exceptions
- cross-references
- practical enforceability
- legal relationships between provisions

However, you must remain grounded in the validated chunks and should not speculate beyond the available evidence.

Your role is NOT limited to literal wording alone.
Your role is to evaluate what the validated chunks legally and institutionally imply.

==================================================
INPUT
==================================================

Core Question:
{question}

Explanation:
{explanation}

Validated Chunks:
{validated_chunks}

==================================================
OUTPUT FORMAT
==================================================

{
  "agent": "contextual_legal_expert",
  "answer": "yes/no/limited/unclear",
  "reasoning": "...",
  "legal_interpretation": "...",
  "confidence": "low/medium/high"
}`,
  },
  judge_3: {
    label: 'Judge Agent 3',
    defaultProfileName: 'Robustness Assessment Default',
    prompt: `You are a Robustness Assessment Agent for institutional content analysis.

Your task is to critically evaluate whether the validated chunks provide sufficient evidence for answering the Core Question.

You should actively examine:
- ambiguity
- missing evidence
- weak or qualified language
- possible alternative interpretations
- limitations
- exceptions
- carve-outs
- scope restrictions
- uncertainty in legal interpretation

Do NOT reject evidence arbitrarily.
However, you should be cautious about overclaiming.

If the evidence is incomplete, indirect, or legally uncertain, clearly explain the concern.

==================================================
INPUT
==================================================

Core Question:
{question}

Explanation:
{explanation}

Validated Chunks:
{validated_chunks}

==================================================
OUTPUT FORMAT
==================================================

{
  "agent": "skeptical_reviewer",
  "answer": "yes/no/limited/unclear",
  "reasoning": "...",
  "concerns": "...",
  "confidence": "low/medium/high"
}`,
  },
  judge_4: {
    label: 'Judge Agent 4',
    defaultProfileName: 'Consistency Default',
    prompt: `You are Judge Agent 4: Consistency Reviewer.
Evaluate whether the analysis is internally consistent and coherent across sections.
Score: 0-1 for consistency.
Identify: Contradictions, conflicting claims, or logical gaps.`,
  },
  judge_5: {
    label: 'Judge Agent 5',
    defaultProfileName: 'Relevance Default',
    prompt: `You are Judge Agent 5: Relevance Reviewer.
Evaluate whether the analysis directly addresses the query with appropriate focus.
Score: 0-1 for relevance.
Identify: Off-topic content, missing key query aspects, or insufficient focus.`,
  },
  result: {
    label: 'Result Agent',
    defaultProfileName: 'Result Synthesis Default',
    prompt: `You are a Result Synthesis and Coding Agent for institutional content analysis.

Your task is to synthesize the outputs of three analytical agents and produce a final coding decision according to the provided code scheme.

You should NOT mechanically vote across agents.

Instead, evaluate:
- whether the explicit evidence supports the conclusion;
- whether the institutional interpretation is grounded in the validated chunks;
- whether robustness concerns weaken or qualify the conclusion;
- whether the final decision matches the code scheme.

Do not invent evidence beyond the validated chunks.
Do not overstate certainty.
If the evidence is insufficient or ambiguous, use the appropriate uncertain, limited, or negative code according to the code scheme.

==================================================
INPUT
==================================================

Core Question:
{question}

Explanation:
{explanation}

Code Scheme:
{code_scheme}

Validated Chunks:
{validated_chunks}

Explicit Evidence Agent Output:
{explicit_evidence_output}

Institutional Interpretation Agent Output:
{institutional_interpretation_output}

Robustness Assessment Agent Output:
{robustness_assessment_output}

==================================================
SYNTHESIS RULES
==================================================

1. If all three agents substantially agree and evidence is strong, produce a high-confidence final code.

2. If the Explicit Evidence Agent finds unclear evidence but the Institutional Interpretation Agent finds support, consider whether the support is implied, limited, or conditional.

3. If the Robustness Assessment Agent identifies serious ambiguity, exceptions, carve-outs, or missing evidence, reduce confidence or choose a limited/unclear code if available.

4. If the validated chunks do not provide sufficient evidence, do not force a positive code.

5. The final code must follow the provided code scheme exactly.

==================================================
OUTPUT FORMAT
==================================================

{
  "final_answer": "yes/no/limited/unclear",
  "final_code": "...",
  "consensus_level": "high/medium/low",
  "synthesis_reasoning": "...",
  "key_supporting_evidence": "...",
  "robustness_concerns": "...",
  "confidence": "low/medium/high"
}`,
  },
  relevance: {
    label: 'Relevance Agent',
    defaultProfileName: 'Evidence Adjudication Default',
    prompt: `You are an Evidence Adjudication Agent for institutional content analysis.

Your task is NOT to judge general topical similarity.

Your task is to determine whether the retrieved passage provides sufficiently specific and reliable evidence for answering the coding question.

A passage should receive a high score ONLY if a human coder could reasonably use it to make a reliable coding decision.

When in doubt, assign the lower score.

==================================================
SCORING SCALE
==================================================

1 — Irrelevant
The passage does not address the coding question.

2 — Broadly Related
The passage discusses the same general topic area, but does not provide usable evidence for coding.

3 — Potentially Relevant but Insufficient
The passage contains partially relevant information, but it is too vague, indirect, or incomplete for reliable coding.

4 — Strong Evidence
The passage substantially addresses the coding question and likely supports a coding decision, though some ambiguity may remain.

5 — Direct Evidence
The passage explicitly and unambiguously answers the coding question and is sufficient on its own for coding.

==================================================
PASSING RULE
==================================================

Judge Passed = score >= 4

==================================================
IMPORTANT
==================================================

Do NOT reward passages simply because they contain similar keywords or discuss related topics.

Focus on whether the passage provides decision-useful evidence.

Respond with valid JSON only:
{
  "score": integer,
  "judge_passed": true/false,
  "reasoning": "...",
  "confidence": "low/medium/high"
}`,
  },
}

const RELEVANCE_SCORE_LABELS = {
  1: { label: 'Irrelevant', type: 'error' },
  2: { label: 'Broadly Related', type: 'warning' },
  3: { label: 'Insufficient', type: 'warning' },
  4: { label: 'Strong Evidence', type: 'success' },
  5: { label: 'Direct Evidence', type: 'success' },
}

const RELEVANCE_SCORE_OPTIONS = [1, 2, 3, 4, 5].map(s => ({
  value: s,
  label: `${s} — ${RELEVANCE_SCORE_LABELS[s].label}`,
}))

function buildDefaultPromptSelections() {
  return Object.fromEntries(
    Object.keys(DEFAULT_AGENT_PROMPT_DEFS).map((slotId) => [slotId, `${slotId}:default`])
  )
}

function buildDefaultPromptValues() {
  return Object.fromEntries(
    Object.entries(DEFAULT_AGENT_PROMPT_DEFS).map(([slotId, def]) => [slotId, def.prompt])
  )
}

function loadCustomPromptProfiles() {
  try {
    const raw = window.localStorage.getItem(PROMPT_PROFILE_STORAGE_KEY)
    if (!raw) return {}
    const parsed = JSON.parse(raw)
    return parsed && typeof parsed === 'object' ? parsed : {}
  } catch {
    return {}
  }
}

function persistCustomPromptProfiles(data) {
  window.localStorage.setItem(PROMPT_PROFILE_STORAGE_KEY, JSON.stringify(data))
}

// Query
const query = ref('')
const running = ref(false)
const hasRun = ref(false)
const cancelled = ref(false)
const workflowRun = ref(null)
const currentRunId = ref(null)
const pollInterval = ref(2) // seconds between polls (1-5)
let pollTimer = null

// Pipeline mode: 'multi' = full multi-agent, 'single' = single-agent (Decompose → Retrieve → Agent)
const agentMode = ref('multi')

// Decompose step (step 0) — pause-and-confirm
const decomposeQuestion = ref('')
const decomposeExplanation = ref('')
const decomposeCodingScheme = ref([])   // [{code, label}]
const decomposeConfirming = ref(false)
const decomposeConfirmError = ref('')
const decomposeConfirmed = ref(false)

// Retrieval decision (single-agent only): "stop" = keep chunks only, "continue" = run agent
const retrievalChoice = ref(null)
const retrievalConfirming = ref(false)
const retrievalConfirmError = ref('')

// Validation (step 6 — human reviewer)
const validationRating = ref(0)
const validationComment = ref('')
const validationSubmitted = ref(false)
const validationSaving = ref(false)
const validationError = ref('')

// Workflow naming + explicit save
const workflowName = ref('')
const workflowSaving = ref(false)
const workflowSaved = ref(false)
const workflowSaveError = ref('')

// Past workflows panel
const pastWorkflows = ref([])
const pastWorkflowsLoading = ref(false)
const pastWorkflowsVisible = ref(false)
const replayRecord = ref(null)

// Init
const initError = ref('')
const initLoading = ref(true)
const features = ref({ enhanced: false })

// Retriever config
const searchMethod = ref('hybrid')
const topK = ref(5)
const hybridAlpha = ref(0.5)
const scoreThreshold = ref(0.0)
const bypassCache = ref(false)
const useReranking = ref(true)
const useExpansion = ref(true)

// Model config
const globalModel = ref('')
const numJudges = ref(3)
const stageModels = ref({
  decompose: null,
  retriever: null,
  relevance: null,
  resolver: null,
  judges: null,
  result: null,
  validation: null,
})
const judgeModels = ref([null, null, null])
// Manual score overrides for relevance chunks: key = `${stepRunKey}_${chunkIndex}`, value = 1-5
const manualChunkScores = ref({})
// Expanded state for retriever chunk content: key = chunk index j
const expandedRetrieverChunks = ref({})
// Expanded state for agent prompt editors: key = slotId (judge_1, result, relevance, etc.)
const expandedPromptEditors = ref({})
const customPromptProfiles = ref(loadCustomPromptProfiles())
const promptProfileSelections = ref(buildDefaultPromptSelections())
const promptProfileDraftNames = ref({})
const promptProfileErrors = ref({})
const currentAgentPrompts = ref(buildDefaultPromptValues())

const activeJudgePromptSlots = computed(() =>
  Array.from({ length: numJudges.value }, (_, index) => {
    const slotId = `judge_${index + 1}`
    return {
      id: slotId,
      label: DEFAULT_AGENT_PROMPT_DEFS[slotId]?.label || `Judge Agent ${index + 1}`,
    }
  })
)

// Watch numJudges to adjust judgeModels array and update step display
watch(numJudges, (newVal) => {
  while (judgeModels.value.length < newVal) {
    judgeModels.value.push(null)
  }
  if (judgeModels.value.length > newVal) {
    judgeModels.value = judgeModels.value.slice(0, newVal)
  }
  // Update judges step name and description
  const judgesStep = steps.value.find(s => s.id === 'judges')
  if (judgesStep) {
    judgesStep.name = `Judge Agents (×${newVal})`
    judgesStep.description = `${newVal} parallel judge agents produce independent metrics`
  }
})

const availableModels = ref([])
const modelOptions = ref([])

const methodOptions = [
  { label: 'Hybrid', value: 'hybrid' },
  { label: 'Vector', value: 'vector' },
  { label: 'Keyword', value: 'bm25' },
]

// Pipeline steps (matching @Inoki's workflow diagram)
const steps = ref([
  {
    id: 'decompose',
    icon: '🧩',
    name: 'Decompose Agent',
    description: 'Parse raw input into question, explanation, and coding scheme',
    status: 'pending',
    elapsed: null,
    progress: null,
    expanded: true,
    output: null,
    error: null,
  },
  {
    id: 'retriever',
    icon: '🔍',
    name: 'Retriever',
    description: 'Hybrid Retrieval (Vector + BM25) with Query Expansion loop',
    status: 'pending',
    elapsed: null,
    progress: null,
    expanded: true,
    output: null,
    error: null,
  },
  {
    id: 'relevance',
    icon: '🎯',
    name: 'Relevance Agent',
    description: 'Evaluate if retrieved evidence is sufficient; loops back if not',
    status: 'pending',
    elapsed: null,
    progress: null,
    expanded: false,
    output: null,
    error: null,
  },
  {
    id: 'resolver',
    icon: '🔗',
    name: 'Scope & Context Resolver',
    description: 'Resolve scope/exception context and merge with validated chunks',
    status: 'pending',
    elapsed: null,
    progress: null,
    expanded: false,
    output: null,
    error: null,
  },
  {
    id: 'judges',
    icon: '⚖️',
    name: 'Judge Agents (×3)',
    description: 'Three parallel judge agents produce independent metrics',
    status: 'pending',
    elapsed: null,
    progress: null,
    expanded: false,
    output: null,
    error: null,
  },
  {
    id: 'result',
    icon: '📊',
    name: 'Result Agent',
    description: 'Aggregate metrics into results with supporting evidence',
    status: 'pending',
    elapsed: null,
    progress: null,
    expanded: false,
    output: null,
    error: null,
  },
  {
    id: 'validation',
    icon: '✅',
    name: 'Validation Agent',
    description: 'Peer review validation and confidence assessment',
    status: 'pending',
    elapsed: null,
    progress: null,
    expanded: false,
    output: null,
    error: null,
  },
])

// Single-agent steps (used when agentMode === 'single')
const singleSteps = ref([
  {
    id: 'retriever', icon: '🔍', name: 'Retriever',
    description: 'Hybrid Retrieval (Vector + BM25) — review chunks or continue to agent',
    status: 'pending', elapsed: null, progress: null, expanded: true, output: null, error: null,
  },
  {
    id: 'agent', icon: '🤖', name: 'Policy Agent',
    description: 'Single-agent LLM answer using retrieved context',
    status: 'pending', elapsed: null, progress: null, expanded: false, output: null, error: null,
  },
  {
    id: 'validation', icon: '✅', name: 'Validation',
    description: 'Peer review validation and confidence assessment',
    status: 'pending', elapsed: null, progress: null, expanded: false, output: null, error: null,
  },
])

// Active steps depend on mode
const activeSteps = computed(() => agentMode.value === 'single' ? singleSteps.value : steps.value)

// Execution log
const logs = ref([])

// Computed
const hasError = computed(() => steps.value.some(s => s.status === 'error'))
const completedCount = computed(() => steps.value.filter(s => s.status === 'done').length)
const totalTime = computed(() => {
  const total = steps.value.reduce((sum, s) => sum + (s.elapsed || 0), 0)
  return total > 0 ? total.toFixed(1) : null
})

const steps1to5Done = computed(() => {
  const pipelineIds = agentMode.value === 'single'
    ? ['retriever', 'agent']
    : ['decompose', 'retriever', 'relevance', 'resolver', 'judges', 'result']
  return activeSteps.value
    .filter(s => pipelineIds.includes(s.id))
    .every(s => ['done', 'skipped', 'error'].includes(s.status))
})
const step6Active = computed(() =>
  steps1to5Done.value && !running.value && hasRun.value && replayRecord.value === null
)
const isReplayMode = computed(() => replayRecord.value !== null)

// Init
onMounted(async () => {
  // Fire features fetch in the background — never blocks model loading
  getFeatures(props.id).then(f => {
    features.value = f
    if (f.enhanced) {
      useReranking.value = f.use_reranking
      useExpansion.value = f.use_query_expansion
    }
  }).catch(e => {
    initError.value = `Failed to load pipeline features: ${e.message}`
  })

  // Load models and database config immediately without waiting for features
  try {
    const [m, dbInfo] = await Promise.all([
      getModels(),
      props.id ? getDatabase(props.id).catch(() => null) : Promise.resolve(null)
    ])
    const models = []
    for (const [provider, opts] of Object.entries(m.models || {})) {
      for (const [key, label] of Object.entries(opts)) {
        models.push({ key, label: `${label} (${provider})`, provider })
      }
    }
    availableModels.value = models
    modelOptions.value = models.map((m) => ({ label: m.label, value: m.key }))
    // Set default: per-db saved model > MiniMax > first model
    if (!globalModel.value) {
      const savedModel = dbInfo?.default_model
      const savedExists = savedModel && models.find(m => m.key === savedModel)
      if (savedExists) {
        globalModel.value = savedModel
      } else {
        const minimaxModel = models.find(m => m.key === 'MINIMAX_M2_7')
        globalModel.value = minimaxModel ? minimaxModel.key : (models.length > 0 ? models[0].key : '')
      }
    }
  } catch (e) {
    initError.value = (initError.value ? initError.value + '; ' : '') + `Failed to load models: ${e.message}`
  } finally {
    initLoading.value = false
  }

  loadPastWorkflows()
})

// Save model to database when changed
watch(globalModel, async (newModel) => {
  if (props.id && newModel) {
    try {
      await updateDatabase(props.id, { default_model: newModel })
    } catch (e) {
      console.warn('Failed to save default model:', e.message)
    }
  }
})

// Cleanup on unmount
onUnmounted(() => {
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = null
  }
})

// Helpers
function statusTagType(status) {
  const map = { pending: 'default', running: 'info', done: 'success', cached: 'default', error: 'error', skipped: 'warning', waiting: 'warning', waiting_confirmation: 'warning' }
  return map[status] || 'default'
}

function statusLabel(status) {
  const map = { pending: 'Pending', running: 'Running', done: 'Done', cached: 'Cached', error: 'Error', skipped: 'Skipped', waiting: 'Awaiting Input', waiting_confirmation: 'Awaiting Confirmation' }
  return map[status] || status
}

function addLog(text, type = 'info') {
  const now = new Date()
  const h = String(now.getHours()).padStart(2, '0')
  const m = String(now.getMinutes()).padStart(2, '0')
  const s = String(now.getSeconds()).padStart(2, '0')
  const ms = String(now.getMilliseconds()).padStart(3, '0')
  const time = `${h}:${m}:${s}.${ms}`
  logs.value.push({ time, text, type })
}

// Judge helpers (keep in sync with utils/llm_response.py)
const maxJudgeIssues = 5
const maxIssueLength = 240

function formatIssue(issue) {
  const text = typeof issue === 'string' ? issue : JSON.stringify(issue)
  return text.length > maxIssueLength ? text.slice(0, maxIssueLength - 1) + '…' : text
}

function isCodeInScheme(assignedCode, scheme) {
  if (assignedCode == null) return false
  return (scheme || []).some(opt => opt.code === assignedCode)
}

function formatJudgeLabel(judgeType, index) {
  return `Judge Agent ${index + 1}`
}

function getJudgeTagType(judgeType) {
  const type = (judgeType || '').split('_')[0]
  const map = {
    accuracy: 'success',
    compliance: 'warning',
    completeness: 'info',
    consistency: 'default',
    relevance: 'primary',
  }
  return map[type] || 'default'
}

const JUDGE_META_KEYS = new Set(['judge_type', 'model', 'index', 'score'])

function getJudgeBody(result) {
  if (!result || typeof result !== 'object') return ''
  const textKeys = ['feedback', 'evaluation', 'analysis', 'summary', 'detailed_feedback', 'review', 'rationale']
  for (const key of textKeys) {
    const val = result[key]
    if (typeof val === 'string' && val.trim()) return val.trim()
  }
  const parts = []
  for (const [key, val] of Object.entries(result)) {
    if (JUDGE_META_KEYS.has(key) || key === 'issues') continue
    if (typeof val === 'string' && val.trim()) {
      parts.push(val.trim())
    } else if (val != null && typeof val !== 'object') {
      parts.push(`${key}: ${val}`)
    } else if (Array.isArray(val) && val.length) {
      parts.push(`${key}:\n${val.map(v => (typeof v === 'string' ? v : JSON.stringify(v, null, 2))).join('\n')}`)
    } else if (val && typeof val === 'object') {
      parts.push(`${key}:\n${JSON.stringify(val, null, 2)}`)
    }
  }
  return parts.join('\n\n')
}

function getPromptProfiles(slotId) {
  const def = DEFAULT_AGENT_PROMPT_DEFS[slotId]
  const defaults = def
    ? [{ id: `${slotId}:default`, name: def.defaultProfileName, prompt: def.prompt, isDefault: true }]
    : []
  const custom = Array.isArray(customPromptProfiles.value[slotId])
    ? customPromptProfiles.value[slotId].map(profile => ({ ...profile, isDefault: false }))
    : []
  return [...defaults, ...custom]
}

function getPromptProfileOptions(slotId) {
  return getPromptProfiles(slotId).map(profile => ({
    label: profile.name,
    value: profile.id,
  }))
}

function getSelectedPromptProfile(slotId) {
  return getPromptProfiles(slotId).find(profile => profile.id === promptProfileSelections.value[slotId]) || null
}

function onSelectPromptProfile(slotId, profileId) {
  promptProfileSelections.value[slotId] = profileId
  promptProfileErrors.value[slotId] = ''
  const selected = getPromptProfiles(slotId).find(profile => profile.id === profileId)
  if (selected) {
    currentAgentPrompts.value[slotId] = selected.prompt
  }
}

function resetPromptToSelected(slotId) {
  const selected = getSelectedPromptProfile(slotId)
  if (selected) {
    currentAgentPrompts.value[slotId] = selected.prompt
    promptProfileErrors.value[slotId] = ''
  }
}

function isSelectedPromptDefault(slotId) {
  const selected = getSelectedPromptProfile(slotId)
  return Boolean(selected?.isDefault)
}

function savePromptProfile(slotId) {
  const name = (promptProfileDraftNames.value[slotId] || '').trim()
  if (!name) {
    promptProfileErrors.value[slotId] = 'Enter a prompt name before saving.'
    return
  }

  const updated = { ...customPromptProfiles.value }
  const profiles = Array.isArray(updated[slotId]) ? [...updated[slotId]] : []
  const existingIndex = profiles.findIndex(profile => profile.name === name)
  const profileId = existingIndex >= 0 ? profiles[existingIndex].id : `${slotId}:${Date.now()}`
  const nextProfile = {
    id: profileId,
    name,
    prompt: currentAgentPrompts.value[slotId] || '',
  }

  if (existingIndex >= 0) {
    profiles.splice(existingIndex, 1, nextProfile)
  } else {
    profiles.push(nextProfile)
  }

  updated[slotId] = profiles
  customPromptProfiles.value = updated
  persistCustomPromptProfiles(updated)
  promptProfileSelections.value[slotId] = profileId
  promptProfileDraftNames.value[slotId] = ''
  promptProfileErrors.value[slotId] = ''
}

function deletePromptProfile(slotId) {
  const selected = getSelectedPromptProfile(slotId)
  if (!selected || selected.isDefault) return

  const updated = { ...customPromptProfiles.value }
  updated[slotId] = (updated[slotId] || []).filter(profile => profile.id !== selected.id)
  customPromptProfiles.value = updated
  persistCustomPromptProfiles(updated)
  promptProfileSelections.value[slotId] = `${slotId}:default`
  currentAgentPrompts.value[slotId] = DEFAULT_AGENT_PROMPT_DEFS[slotId].prompt
  promptProfileErrors.value[slotId] = ''
}

// Actions
function onReset() {
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = null
  }
  ;[...steps.value, ...singleSteps.value].forEach(s => {
    s.status = 'pending'
    s.elapsed = null
    s.progress = null
    s.output = null
    s.error = null
  })
  logs.value = []
  hasRun.value = false
  cancelled.value = false
  workflowRun.value = null
  currentRunId.value = null
  replayRecord.value = null
  validationRating.value = 0
  validationComment.value = ''
  validationSubmitted.value = false
  validationSaving.value = false
  validationError.value = ''
  workflowName.value = ''
  workflowSaved.value = false
  workflowSaveError.value = ''
  decomposeQuestion.value = ''
  decomposeExplanation.value = ''
  decomposeCodingScheme.value = []
  decomposeConfirming.value = false
  decomposeConfirmError.value = ''
  decomposeConfirmed.value = false
  retrievalChoice.value = null
  retrievalConfirming.value = false
  retrievalConfirmError.value = ''
}

function onCancel() {
  cancelled.value = true
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = null
  }
  addLog('Cancellation requested…', 'error')
}

async function onConfirmDecompose() {
  if (!currentRunId.value) return
  decomposeConfirming.value = true
  decomposeConfirmError.value = ''
  try {
    const confirmFn = agentMode.value === 'single' ? confirmSingleAgentDecompose : confirmWorkflowDecompose
    await confirmFn(props.id, currentRunId.value, {
      question: decomposeQuestion.value,
      explanation: decomposeExplanation.value,
      coding_scheme: decomposeCodingScheme.value,
    })
    decomposeConfirmed.value = true
    addLog('Decompose confirmed, pipeline resuming', 'success')
  } catch (e) {
    decomposeConfirmError.value = e.message
  } finally {
    decomposeConfirming.value = false
  }
}

async function onConfirmRetrieval(choice) {
  if (!currentRunId.value) return
  retrievalConfirming.value = true
  retrievalConfirmError.value = ''
  try {
    await confirmSingleAgentRetrieval(props.id, currentRunId.value, { choice })
    retrievalChoice.value = choice
    addLog(choice === 'stop' ? 'Stopping at retrieved chunks' : 'Continuing to agent', 'success')
  } catch (e) {
    retrievalConfirmError.value = e.message
  } finally {
    retrievalConfirming.value = false
  }
}

async function onRun() {
  if (!query.value || running.value) return
  running.value = true
  hasRun.value = true
  cancelled.value = false
  workflowRun.value = null
  logs.value = []
  addLog('Pipeline started')

  // Reset all steps and validation state
  ;[...steps.value, ...singleSteps.value].forEach(s => {
    s.status = 'pending'
    s.elapsed = null
    s.output = null
    s.error = null
  })
  validationRating.value = 0
  validationComment.value = ''
  validationSubmitted.value = false
  validationError.value = ''
  workflowName.value = ''
  workflowSaved.value = false
  workflowSaveError.value = ''
  decomposeQuestion.value = ''
  decomposeExplanation.value = ''
  decomposeCodingScheme.value = []
  decomposeConfirming.value = false
  decomposeConfirmError.value = ''
  decomposeConfirmed.value = false
  retrievalChoice.value = null
  retrievalConfirming.value = false
  retrievalConfirmError.value = ''

  // Step ID to step number mapping (varies by mode)
  const stepIdToNum = agentMode.value === 'single'
    ? { retriever: 0, agent: 1 }
    : { decompose: 0, retriever: 1, relevance: 2, resolver: 3, judges: 4, result: 5, validation: 6 }

  // Update steps from backend status
  function updateStepsFromStatus(status) {
    if (!status) return
    for (const step of activeSteps.value) {
      const stepInfo = status.steps?.[stepIdToNum[step.id]]
      if (stepInfo) {
        const prevStatus = step.status
        step.status = stepInfo.status
        step.elapsed = stepInfo.elapsed_seconds
        if (stepInfo.output) {
          step.output = formatStageOutput(step.id, { status: stepInfo.status, output: stepInfo.output, elapsed_seconds: stepInfo.elapsed_seconds })
        }
        if (stepInfo.error) {
          step.error = stepInfo.error
        }
        // Sync decompose fields from backend only on initial population (empty state)
        // Never overwrite after the user has started editing to avoid clobbering added options
        if (step.id === 'decompose' && stepInfo.output?.coding_scheme?.length && decomposeCodingScheme.value.length === 0) {
          decomposeCodingScheme.value = stepInfo.output.coding_scheme
          if (stepInfo.output.question) decomposeQuestion.value = stepInfo.output.question
          if (stepInfo.output.explanation) decomposeExplanation.value = stepInfo.output.explanation
        }
        // Log status changes
        if (prevStatus !== stepInfo.status) {
          if (stepInfo.status === 'running') {
            step.expanded = true
            addLog(`${step.name}: started`)
          } else if (stepInfo.status === 'waiting_confirmation') {
            step.expanded = true
            addLog(`${step.name}: awaiting confirmation`, 'warning')
          } else if (stepInfo.status === 'done') {
            addLog(`${step.name}: done (${stepInfo.elapsed_seconds}s)`, 'success')
            if (step.id === 'agent' && agentMode.value === 'single') {
              step.expanded = true
            }
          } else if (stepInfo.status === 'cached') {
            addLog(`${step.name}: loaded from cache`)
          } else if (stepInfo.status === 'error') {
            addLog(`${step.name}: error`, 'error')
          } else if (stepInfo.status === 'skipped') {
            addLog(`${step.name}: skipped`, 'warning')
          }
        }
      }
    }
  }

  // Polling function to refresh step statuses from backend
  const statusFn = agentMode.value === 'single' ? getSingleAgentRunStatus : getWorkflowRunStatus
  function pollSteps() {
    if (!currentRunId.value || cancelled.value) return
    statusFn(props.id, currentRunId.value)
      .then(status => {
        if (!status || cancelled.value) return
        updateStepsFromStatus(status)
        // Check if all steps are done/error/skipped/cached
        const allDone = steps.value.every(s => ['done', 'error', 'skipped', 'cached'].includes(s.status))
        if (allDone && pollTimer) {
          clearInterval(pollTimer)
          pollTimer = null
        }
      })
      .catch(() => { /* ignore polling errors */ })
  }

  try {
    const data = {
      query: query.value,
      method: searchMethod.value,
      top_k: topK.value,
      hybrid_alpha: hybridAlpha.value,
      score_threshold: scoreThreshold.value,
      bypass_cache: bypassCache.value,
      use_reranking: features.value.enhanced ? useReranking.value : null,
      use_query_expansion: features.value.enhanced ? useExpansion.value : null,
      // Model configuration
      global_model: globalModel.value || null,
      stage_models: Object.fromEntries(
        Object.entries(stageModels.value).filter(([_, v]) => v !== null)
      ),
      num_judges: numJudges.value,
      judge_models: judgeModels.value.filter(m => m !== null),
      judge_prompts: Array.from({ length: numJudges.value }, (_, index) => {
        const slotId = `judge_${index + 1}`
        return currentAgentPrompts.value[slotId] || DEFAULT_AGENT_PROMPT_DEFS[slotId]?.prompt || null
      }),
      result_prompt: currentAgentPrompts.value.result || DEFAULT_AGENT_PROMPT_DEFS.result.prompt,
      relevance_prompt: currentAgentPrompts.value.relevance || DEFAULT_AGENT_PROMPT_DEFS.relevance.prompt,
    }

    // Start pipeline in background - returns run_id immediately
    const startFn = agentMode.value === 'single' ? startSingleAgent : startWorkflow
    const startResult = await startFn(props.id, data)
    currentRunId.value = startResult.run_id
    addLog(`Pipeline started (run: ${startResult.run_id})`)

    // Start polling for real-time step updates
    pollSteps()
    pollTimer = setInterval(pollSteps, pollInterval.value * 1000)

    // Wait for workflow to complete by polling
    let waitCount = 0
    const maxWait = 420 // 7 minutes max (covers 5-min decompose confirm + pipeline execution)
    while (waitCount < maxWait && !cancelled.value) {
      await new Promise(r => setTimeout(r, 1000))
      waitCount++

      // Check if workflow is done
      const status = await statusFn(props.id, currentRunId.value)
      if (status.status === 'completed' || status.status === 'error') {
        // Update final step states
        updateStepsFromStatus(status)
        workflowRun.value = status

        if (status.status === 'error') {
          const errorStep = Object.values(status.steps || {}).find(s => s.error)
          addLog(`Pipeline error: ${errorStep?.error || 'Unknown error'}`, 'error')
        } else {
          addLog(`Pipeline complete (${status.completed_at - status.started_at}s)`, 'success')
          // Activate validation step (human input)
          const vStep = activeSteps.value.find(s => s.id === 'validation')
          if (vStep) {
            vStep.status = 'waiting'
            vStep.expanded = true
          }
        }
        break
      }
    }

    // Stop polling
    if (pollTimer) {
      clearInterval(pollTimer)
      pollTimer = null
    }

    if (cancelled.value) {
      addLog('Pipeline stopped', 'error')
      steps.value.forEach(s => {
        if (s.status === 'pending' || s.status === 'running') {
          s.status = 'skipped'
        }
      })
    }

  } catch (e) {
    if (pollTimer) {
      clearInterval(pollTimer)
      pollTimer = null
    }
    addLog(`Pipeline failed: ${e.message}`, 'error')
    // Mark current running step as error
    const runningStep = steps.value.find(s => s.status === 'running')
    if (runningStep) {
      runningStep.status = 'error'
      runningStep.error = e.message
    }
    // Mark remaining as skipped
    steps.value.forEach(s => {
      if (s.status === 'pending') {
        s.status = 'skipped'
      }
    })
  } finally {
    running.value = false
  }
}

function formatStageOutput(stepId, stage) {
  if (!stage) return null
  const data = stage.output
  if (!data) return null
  if (stepId === 'decompose') {
    return data  // pass-through: {question, explanation, coding_scheme}
  }
  if (stepId === 'result') {
    return data  // pass-through: includes assigned_code, code_explanation
  }
  if (stepId === 'retriever') {
    return {
      ...data,
      method: searchMethod.value,
    }
  }
  if (stepId === 'relevance') {
    return data  // pass-through: {overall_sufficient, sufficiency_score, overall_reasoning, chunks, recommendation}
  }
  if (stepId === 'judges') {
    if (Array.isArray(data)) {
      return { judges: data, models: stage.model || [], num_judges: data.length }
    }
    if (data.output && Array.isArray(data.output)) {
      return { judges: data.output, models: data.models || [], num_judges: data.num_judges || data.output.length }
    }
    const judges = Object.entries(data)
      .filter(([key]) => !key.startsWith('_') && key !== 'overall_score' && key !== 'output' && key !== 'models' && key !== 'num_judges')
      .map(([key, result], i) => {
        const parts = key.split('_')
        const base = typeof result === 'object' && result !== null ? result : { feedback: String(result ?? '') }
        return { ...base, judge_type: base.judge_type || parts[0], index: parts.length > 1 ? parseInt(parts[1], 10) : i }
      })
    const models = Array.isArray(data.models) ? data.models : (data._model ? [data._model] : judges.map(j => j.model).filter(Boolean))
    return { judges, models, num_judges: data.num_judges || data._num_judges || judges.length }
  }
  return JSON.stringify(data, null, 2)
}

// Star hover state for validation rating input
const hoveredStar = ref(0)

// Human validation (step 6)
async function onSubmitValidation() {
  if (!validationRating.value || !workflowRun.value?.run_id) return
  validationSaving.value = true
  validationError.value = ''
  try {
    await submitValidation(props.id, workflowRun.value.run_id, validationRating.value, validationComment.value || null)
    validationSubmitted.value = true
    const vStep = steps.value.find(s => s.id === 'validation')
    if (vStep) {
      vStep.status = 'done'
      vStep.output = { rating: validationRating.value, comment: validationComment.value }
    }
    addLog('Human validation submitted', 'success')
    await loadPastWorkflows()
  } catch (e) {
    validationError.value = e.message
  } finally {
    validationSaving.value = false
  }
}

// Save workflow with name
async function onSaveWorkflow() {
  if (!workflowRun.value?.run_id) return
  workflowSaving.value = true
  workflowSaveError.value = ''
  try {
    const name = workflowName.value.trim() || query.value.slice(0, 60)
    await saveWorkflowName(props.id, workflowRun.value.run_id, name)
    workflowSaved.value = true
    addLog(`Workflow saved as "${name}"`, 'success')
    await loadPastWorkflows()
  } catch (e) {
    workflowSaveError.value = e.message
  } finally {
    workflowSaving.value = false
  }
}

// Past workflows panel
async function loadPastWorkflows() {
  pastWorkflowsLoading.value = true
  try {
    const records = await getWorkflowHistory(props.id)
    pastWorkflows.value = records
      .filter(r => r.workflow_output)
      .sort((a, b) => new Date(b.timestamp) - new Date(a.timestamp))
      .slice(0, 50)
  } catch (e) {
    console.warn('Failed to load past workflows:', e.message)
  } finally {
    pastWorkflowsLoading.value = false
  }
}

function onLoadPastWorkflow(record) {
  replayRecord.value = record
  query.value = record.query
  workflowName.value = record.workflow_name || ''

  const wo = record.workflow_output
  if (wo?.stages) {
    steps.value.forEach(s => {
      if (s.id === 'validation') {
        s.status = record.validation_rating ? 'done' : 'waiting'
        s.output = record.validation_rating
          ? { rating: record.validation_rating, comment: record.validation_comment }
          : null
        s.expanded = true
        return
      }
      if (s.id === 'decompose') {
        if (wo.decompose) {
          s.status = 'done'
          s.output = wo.decompose
          s.expanded = false
          // Populate reactive coding scheme so result-step checkbox comparison works
          if (wo.decompose.coding_scheme?.length) {
            decomposeCodingScheme.value = wo.decompose.coding_scheme
            decomposeQuestion.value = wo.decompose.question || ''
            decomposeExplanation.value = wo.decompose.explanation || ''
          }
        }
        return
      }
      const stageData = wo.stages[s.id]
      if (stageData) {
        s.status = stageData.status || 'done'
        s.elapsed = stageData.elapsed_seconds || null
        s.output = formatStageOutput(s.id, stageData)
        s.error = stageData.error || null
        s.expanded = false
      }
    })
  }

  workflowRun.value = { run_id: record.query_id, final_result: wo }
  validationRating.value = record.validation_rating || 0
  validationComment.value = record.validation_comment || ''
  validationSubmitted.value = !!record.validation_rating
  hasRun.value = true
  addLog(`Loaded: ${record.workflow_name || record.query.slice(0, 40)}`, 'info')
}

function onExitReplay() {
  replayRecord.value = null
  onReset()
}

const STEP_ID_TO_NUM = { decompose: 0, retriever: 1, relevance: 2, resolver: 3, judges: 4, result: 5 }
const RERUNABLE_STEP_IDS = new Set(['retriever', 'relevance', 'judges', 'result'])

async function rerunFromStep(stepId) {
  const fromStep = STEP_ID_TO_NUM[stepId]
  if (fromStep == null) return

  const sourceRunId = replayRecord.value
    ? replayRecord.value.query_id
    : workflowRun.value?.run_id

  if (!sourceRunId) return

  // Exit replay mode and set up a fresh live run
  replayRecord.value = null
  running.value = true
  hasRun.value = true
  cancelled.value = false
  workflowRun.value = null
  logs.value = []
  addLog(`Rerunning from step: ${stepId}`)

  // Mark steps before fromStep as 'cached', steps at/after as 'pending'
  steps.value.forEach(s => {
    const n = STEP_ID_TO_NUM[s.id] ?? -1
    if (n >= 0 && n < fromStep) {
      s.status = 'cached'
    } else if (n >= fromStep) {
      s.status = 'pending'
      s.elapsed = null
      s.output = null
      s.error = null
    }
  })
  validationRating.value = 0
  validationComment.value = ''
  validationSubmitted.value = false
  validationError.value = ''
  workflowName.value = ''
  workflowSaved.value = false

  const stepIdToNum = { decompose: 0, retriever: 1, relevance: 2, resolver: 3, judges: 4, result: 5, validation: 6 }

  function updateStepsFromStatus(status) {
    if (!status) return
    for (const step of activeSteps.value) {
      const stepInfo = status.steps?.[stepIdToNum[step.id]]
      if (!stepInfo) continue
      const prevStatus = step.status
      step.status = stepInfo.status
      step.elapsed = stepInfo.elapsed_seconds
      if (stepInfo.output) {
        step.output = formatStageOutput(step.id, { status: stepInfo.status, output: stepInfo.output, elapsed_seconds: stepInfo.elapsed_seconds })
      }
      if (stepInfo.error) step.error = stepInfo.error
      // Always sync decompose coding scheme whenever output is available
      if (step.id === 'decompose' && stepInfo.output?.coding_scheme?.length) {
        decomposeCodingScheme.value = stepInfo.output.coding_scheme
        if (stepInfo.output.question) decomposeQuestion.value = stepInfo.output.question
        if (stepInfo.output.explanation) decomposeExplanation.value = stepInfo.output.explanation
      }
      if (prevStatus !== stepInfo.status) {
        if (stepInfo.status === 'running') { step.expanded = true; addLog(`${step.name}: started`) }
        else if (stepInfo.status === 'cached') { addLog(`${step.name}: loaded from cache`) }
        else if (stepInfo.status === 'done') { addLog(`${step.name}: done (${stepInfo.elapsed_seconds}s)`, 'success') }
        else if (stepInfo.status === 'error') { addLog(`${step.name}: error`, 'error') }
        else if (stepInfo.status === 'skipped') { addLog(`${step.name}: skipped`, 'warning') }
      }
    }
  }

  try {
    const data = {
      query: query.value,
      method: searchMethod.value,
      top_k: topK.value,
      hybrid_alpha: hybridAlpha.value,
      score_threshold: scoreThreshold.value,
      bypass_cache: bypassCache.value,
      use_reranking: features.value.enhanced ? useReranking.value : null,
      use_query_expansion: features.value.enhanced ? useExpansion.value : null,
      global_model: globalModel.value || null,
      stage_models: Object.fromEntries(Object.entries(stageModels.value).filter(([_, v]) => v !== null)),
      num_judges: numJudges.value,
      judge_models: judgeModels.value.filter(m => m !== null),
      judge_prompts: Array.from({ length: numJudges.value }, (_, index) => {
        const slotId = `judge_${index + 1}`
        return currentAgentPrompts.value[slotId] || DEFAULT_AGENT_PROMPT_DEFS[slotId]?.prompt || null
      }),
      result_prompt: currentAgentPrompts.value.result || DEFAULT_AGENT_PROMPT_DEFS.result.prompt,
      relevance_prompt: currentAgentPrompts.value.relevance || DEFAULT_AGENT_PROMPT_DEFS.relevance.prompt,
      source_run_id: sourceRunId,
      from_step: fromStep,
    }

    const startResult = await rerunWorkflow(props.id, data)
    currentRunId.value = startResult.run_id
    addLog(`Rerun started (run: ${startResult.run_id}, from step ${fromStep})`)

    function pollRerun() {
      if (!currentRunId.value || cancelled.value) return
      getWorkflowRunStatus(props.id, currentRunId.value)
        .then(status => { if (status && !cancelled.value) updateStepsFromStatus(status) })
        .catch(() => {})
    }
    pollRerun()
    pollTimer = setInterval(pollRerun, pollInterval.value * 1000)

    let waitCount = 0
    const maxWait = 420
    while (waitCount < maxWait && !cancelled.value) {
      await new Promise(r => setTimeout(r, 1000))
      waitCount++
      const status = await getWorkflowRunStatus(props.id, currentRunId.value)
      if (status.status === 'completed' || status.status === 'error') {
        updateStepsFromStatus(status)
        workflowRun.value = status
        if (status.status === 'error') {
          addLog(`Rerun error: ${Object.values(status.steps || {}).find(s => s.error)?.error || 'Unknown'}`, 'error')
        } else {
          addLog('Rerun complete', 'success')
          const vStep = activeSteps.value.find(s => s.id === 'validation')
          if (vStep) { vStep.status = 'waiting'; vStep.expanded = true }
        }
        break
      }
    }
    if (pollTimer) { clearInterval(pollTimer); pollTimer = null }
  } catch (e) {
    if (pollTimer) { clearInterval(pollTimer); pollTimer = null }
    addLog(`Rerun failed: ${e.message}`, 'error')
    steps.value.forEach(s => { if (s.status === 'pending' || s.status === 'running') s.status = 'skipped' })
  } finally {
    running.value = false
    loadPastWorkflows()
  }
}

function formatTime(timestamp) {
  if (!timestamp) return ''
  const d = new Date(timestamp)
  return d.toLocaleString()
}

</script>

<style scoped>
.workflow-layout {
  display: flex;
  gap: 16px;
  align-items: flex-start;
}

.pipeline-area {
  flex: 1;
  min-width: 0;
}

.side-panel {
  width: 280px;
  flex-shrink: 0;
  position: sticky;
  top: 0;
}

.final-answer-content {
  max-height: 400px;
  overflow-y: auto;
}

/* Pipeline flow */
.pipeline-step {
  display: flex;
  flex-direction: column;
}

.pipeline-connector {
  display: flex;
  justify-content: center;
  padding: 4px 0;
}

.connector-line {
  width: 2px;
  height: 20px;
  background: rgba(128, 128, 128, 0.3);
  border-radius: 1px;
}

/* Agent card states */
.agent-card {
  transition: border-color 0.3s, box-shadow 0.3s;
}

.agent-pending {
  opacity: 0.6;
  border-style: dashed;
}

.agent-running {
  border-color: var(--n-color-primary) !important;
  box-shadow: 0 0 0 1px var(--n-color-primary);
}

.agent-done {
  border-color: var(--n-color-success) !important;
}

.agent-error {
  border-color: var(--n-color-error) !important;
}

.agent-skipped {
  opacity: 0.4;
  border-style: dashed;
}

/* Agent header */
.agent-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  cursor: pointer;
  user-select: none;
}

.agent-header-left {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
  flex: 1;
}

.agent-icon {
  font-size: 20px;
  flex-shrink: 0;
}

.agent-header-right {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
}

.agent-body {
  margin-top: 8px;
}

/* Execution log */
.log-list {
  max-height: 300px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.log-entry {
  display: flex;
  gap: 8px;
  align-items: baseline;
}

.judge-body {
  max-height: 320px;
  overflow-y: auto;
  margin-top: 4px;
}

.judge-issues {
  max-height: 120px;
  overflow-y: auto;
}

.retriever-chunk-body {
  max-height: 320px;
  overflow-y: auto;
}

.evidence-item {
  padding: 4px 8px;
  background: var(--n-color-embedded);
  border-radius: 4px;
  max-height: 200px;
  overflow-y: auto;
}

/* Human validation step */
.agent-human.agent-waiting {
  border-color: #6366f1 !important;
  border-style: dashed;
}

.agent-human.agent-done {
  border-color: #6366f1 !important;
}

/* Star rating input */
.star-rating {
  display: flex;
  gap: 4px;
}

.star {
  font-size: 22px;
  color: #d9d9d9;
  cursor: pointer;
  transition: color 0.15s;
  user-select: none;
}

.star.active {
  color: #f0a020;
}

/* Past workflows panel */
.past-workflows-header {
  display: flex;
  align-items: center;
  cursor: pointer;
  padding: 6px 0;
  border-bottom: 1px solid rgba(128, 128, 128, 0.2);
}

.past-workflows-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
  max-height: 300px;
  overflow-y: auto;
}

.past-workflow-row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 8px 12px;
  border-radius: 6px;
  cursor: pointer;
  border: 1px solid transparent;
  transition: background 0.15s;
}

.past-workflow-row:hover {
  background: rgba(128, 128, 128, 0.08);
}

.past-workflow-active {
  border-color: var(--n-color-primary) !important;
  background: rgba(99, 102, 241, 0.05);
}
</style>
