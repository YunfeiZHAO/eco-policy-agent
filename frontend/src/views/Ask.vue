<template>
  <div>
    <n-space justify="space-between" align="flex-end" style="margin-bottom: 24px">
      <n-space align="center">
        <n-button text @click="router.push('/')">← Databases</n-button>
        <n-text tag="h2" style="font-size: 22px; font-weight: 600">Ask</n-text>
      </n-space>
      <n-radio-group v-model:value="mode" size="small">
        <n-radio-button value="rag">RAG Search</n-radio-button>
        <n-radio-button value="agent">Agent Chat</n-radio-button>
      </n-radio-group>
    </n-space>

    <n-alert v-if="initError" type="error" style="margin-bottom: 16px">{{ initError }}</n-alert>

    <template v-if="mode === 'rag'">
      <n-card size="small" title="Question Packet" style="margin-bottom: 16px">
        <n-input
          v-model:value="questionPacketInput"
          type="textarea"
          :rows="8"
          placeholder="Paste the full codebook question here, including the core question, Explanation, and coding scheme…"
          @keydown.ctrl.enter="onSearch"
          @keydown.meta.enter="onSearch"
        />
        <n-text depth="3" style="font-size: 11px; margin-top: 4px; display: block">
          Paste the full prompt once. The app will route different parts to retrieval, judge, and agent analysis automatically.
        </n-text>
        <n-grid :cols="3" :x-gap="12" style="margin-top: 14px">
          <n-gi>
            <n-card size="small" embedded>
              <n-text strong>Core Question</n-text>
              <n-text depth="3" style="display: block; margin-top: 6px; white-space: pre-wrap">
                {{ questionPacket.core_question || 'Not parsed yet' }}
              </n-text>
            </n-card>
          </n-gi>
          <n-gi>
            <n-card size="small" embedded>
              <n-text strong>Semantic Explanation</n-text>
              <n-text depth="3" style="display: block; margin-top: 6px; white-space: pre-wrap">
                {{ questionPacket.semantic_explanation || 'Not detected' }}
              </n-text>
            </n-card>
          </n-gi>
          <n-gi>
            <n-card size="small" embedded>
              <n-text strong>Coding Scheme</n-text>
              <n-text depth="3" style="display: block; margin-top: 6px; white-space: pre-wrap">
                {{ questionPacket.coding_scheme_text || 'Not detected' }}
              </n-text>
            </n-card>
          </n-gi>
        </n-grid>
      </n-card>

      <n-card size="small" title="Stage Mapping" style="margin-bottom: 16px">
        <n-grid :cols="3" :x-gap="12">
          <n-gi>
            <n-card size="small" embedded>
              <n-text strong>RAG Search Uses</n-text>
              <n-space size="small" style="margin-top: 8px" wrap>
                <n-tag size="small" type="primary">Core Question</n-tag>
                <n-tag size="small">Compact Retrieval Query</n-tag>
              </n-space>
              <n-text depth="3" style="display: block; margin-top: 8px">
                Current retrieval query: {{ questionPacket.core_question || 'Not ready' }}
              </n-text>
            </n-card>
          </n-gi>
          <n-gi>
            <n-card size="small" embedded>
              <n-text strong>Judge Agent Uses</n-text>
              <n-space size="small" style="margin-top: 8px" wrap>
                <n-tag size="small" type="warning">Core Question</n-tag>
                <n-tag size="small" type="warning">Semantic Explanation</n-tag>
              </n-space>
              <n-text depth="3" style="display: block; margin-top: 8px">
                Judge checks whether retrieved chunks match the intended meaning, not just the same words.
              </n-text>
            </n-card>
          </n-gi>
          <n-gi>
            <n-card size="small" embedded>
              <n-text strong>Agent Analysis Uses</n-text>
              <n-space size="small" style="margin-top: 8px" wrap>
                <n-tag size="small" type="success">Core Question</n-tag>
                <n-tag size="small" type="success">Semantic Explanation</n-tag>
                <n-tag size="small" type="success">Coding Scheme</n-tag>
              </n-space>
              <n-text depth="3" style="display: block; margin-top: 8px">
                Downstream agents use the full question packet plus the validated evidence bundle.
              </n-text>
            </n-card>
          </n-gi>
        </n-grid>
      </n-card>

      <n-card size="small" title="Parameters" style="margin-bottom: 16px">
        <n-grid :cols="3" :x-gap="16">
          <n-gi>
            <n-form-item label="Method">
              <n-select v-model:value="searchMethod" :options="methodOptions" />
            </n-form-item>
          </n-gi>
          <n-gi>
            <n-form-item label="Top K">
              <n-input-number v-model:value="topK" :min="1" :max="20" style="width: 100%" />
            </n-form-item>
          </n-gi>
          <n-gi>
            <n-form-item label=" ">
              <n-button type="primary" block :loading="searching" :disabled="!questionPacket.core_question" @click="onSearch">
                Search
              </n-button>
            </n-form-item>
          </n-gi>
        </n-grid>

        <n-collapse style="margin-top: 8px">
          <n-collapse-item title="Advanced Options">
            <n-grid :cols="2" :x-gap="16" :y-gap="12">
              <n-gi v-if="searchMethod === 'hybrid'">
                <n-text depth="3" style="font-size: 12px; display: block; margin-bottom: 4px; min-width: 240px; white-space: nowrap">
                  Alpha: Vector {{ (hybridAlpha * 100).toFixed(0) }}% / BM25 {{ ((1 - hybridAlpha) * 100).toFixed(0) }}%
                </n-text>
                <n-slider v-model:value="hybridAlpha" :min="0" :max="1" :step="0.1" />
              </n-gi>
              <n-gi>
                <n-text depth="3" style="font-size: 12px; display: block; margin-bottom: 4px; min-width: 160px; white-space: nowrap">
                  Score Threshold: {{ scoreThreshold.toFixed(2) }}
                </n-text>
                <n-slider v-model:value="scoreThreshold" :min="0" :max="1" :step="0.05" />
              </n-gi>
              <n-gi>
                <n-space vertical size="small">
                  <n-checkbox v-model:checked="bypassCache">Bypass cache</n-checkbox>
                  <template v-if="features.enhanced">
                    <n-checkbox v-model:checked="useReranking" @update:checked="onFeatureChange">Reranking</n-checkbox>
                    <n-checkbox v-model:checked="useExpansion" @update:checked="onFeatureChange">Query Expansion</n-checkbox>
                  </template>
                </n-space>
              </n-gi>
            </n-grid>
          </n-collapse-item>
        </n-collapse>
      </n-card>

      <n-grid :cols="1" :x-gap="16" style="margin-bottom: 16px">
        <n-gi>
          <n-card size="small" title="Judge Loop">
            <n-space vertical :size="12">
              <n-checkbox v-if="features.enhanced" v-model:checked="useJudgeAgent" @update:checked="onFeatureChange">
                Enable Judge Agent
              </n-checkbox>
              <n-grid :cols="2" :x-gap="12">
                <n-gi>
                  <n-form-item label="Max Retry Rounds">
                    <n-input-number
                      v-model:value="maxJudgeRounds"
                      :min="1"
                      :max="5"
                      :disabled="!useJudgeAgent"
                      style="width: 100%"
                      @update:value="onFeatureChange"
                    />
                  </n-form-item>
                </n-gi>
                <n-gi>
                  <n-form-item label="Min Relevant Chunks">
                    <n-input-number
                      v-model:value="minRelevantChunks"
                      :min="1"
                      :max="10"
                      :disabled="!useJudgeAgent"
                      style="width: 100%"
                      @update:value="onFeatureChange"
                    />
                  </n-form-item>
                </n-gi>
              </n-grid>
              <n-alert type="info" :show-icon="false">
                The Judge Agent first evaluates candidate chunks from hybrid retrieval. Only after a chunk passes judge do we backfill definitions, scope, and exceptions from the same treaty source.
              </n-alert>
              <n-space size="small" wrap>
                <n-tag size="small" type="warning">Uses Core Question</n-tag>
                <n-tag size="small" type="warning">Uses Semantic Explanation</n-tag>
                <n-tag size="small">Ignores Coding Scheme</n-tag>
              </n-space>
              <n-space v-if="searchResults?.results?.length" size="small" wrap>
                <n-tag size="small">{{ useJudgeAgent ? 'Judge Enabled' : 'Judge Disabled' }}</n-tag>
                <n-tag size="small">Selected {{ selectedResults.length }}</n-tag>
                <n-tag size="small">Results {{ searchResults.num_results }}</n-tag>
                <n-tag
                  v-if="judgeSummary.maxRound"
                  size="small"
                  type="warning"
                >
                  Last Round {{ judgeSummary.maxRound }}
                </n-tag>
                <n-tag
                  v-if="judgeSummary.passedCount"
                  size="small"
                  type="success"
                >
                  Passed {{ judgeSummary.passedCount }}
                </n-tag>
                <n-tag
                  v-if="judgeSummary.rejectedCount"
                  size="small"
                  type="error"
                >
                  Rejected {{ judgeSummary.rejectedCount }}
                </n-tag>
              </n-space>
            </n-space>
          </n-card>
        </n-gi>
      </n-grid>

      <n-card size="small" title="Retrieval Strategy" style="margin-bottom: 16px">
        <n-grid :cols="3" :x-gap="16" :y-gap="12">
          <n-gi>
            <n-statistic label="Hybrid Alpha" :value="hybridAlpha" />
          </n-gi>
          <n-gi>
            <n-statistic label="Top K" :value="topK" />
          </n-gi>
          <n-gi>
            <n-space vertical size="small">
              <n-tag size="small" :type="useExpansion ? 'success' : 'default'">
                Query Expansion {{ useExpansion ? 'On' : 'Off' }}
              </n-tag>
              <n-tag size="small" :type="useJudgeAgent ? 'warning' : 'default'">
                Judge Loop {{ useJudgeAgent ? 'On' : 'Off' }}
              </n-tag>
            </n-space>
          </n-gi>
        </n-grid>
      </n-card>

      <n-alert v-if="searchError" type="error" style="margin-bottom: 16px">{{ searchError }}</n-alert>

      <n-card v-if="searchResults" size="small" style="margin-bottom: 16px">
        <n-space justify="space-between" align="center">
          <n-text depth="3" style="font-size: 13px">
            {{ searchResults.num_results }} results in {{ searchResults.elapsed_seconds }}s
          </n-text>
          <n-space>
            <n-tag v-if="searchResults.hybrid_alpha != null" size="small">Alpha: {{ searchResults.hybrid_alpha }}</n-tag>
            <n-tag size="small">{{ searchMethod }}</n-tag>
            <n-tag v-if="useJudgeAgent" type="warning" size="small">Judge {{ maxJudgeRounds }}r / min {{ minRelevantChunks }}</n-tag>
          </n-space>
        </n-space>
        <n-space justify="space-between" align="center" style="margin-top: 12px">
          <n-space>
            <n-checkbox
              :checked="allSelected"
              :indeterminate="someSelected"
              @update:checked="toggleSelectAll"
            >
              Select all
            </n-checkbox>
            <n-button quaternary size="small" :disabled="!selectedResults.length" @click="clearSelection">Clear selection</n-button>
          </n-space>
          <n-space>
            <n-button quaternary :disabled="!selectedResults.length" @click="moveSelectedToAgent">
              Next Step
            </n-button>
            <n-button type="primary" :disabled="!selectedResults.length || importLoading" :loading="importLoading" @click="sendSelectedToAgent">
              Send To Agent
            </n-button>
          </n-space>
        </n-space>
      </n-card>

      <n-space vertical :size="12">
        <n-card v-for="(r, i) in searchResults?.results" :key="resultKey(r, i)" size="small">
          <div style="display: flex; gap: 12px; align-items: flex-start">
            <n-checkbox
              :checked="isSelected(resultKey(r, i))"
              style="margin-top: 2px"
              @update:checked="toggleSelected(resultKey(r, i), r)"
            />
            <div style="flex: 1; min-width: 0">
              <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 8px; font-size: 13px">
                <n-text strong type="primary">#{{ i + 1 }}</n-text>
                <n-text depth="3" style="flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap">
                  {{ r.source || r.metadata?.source || 'Unknown' }}
                </n-text>
                <n-space v-if="r.combined_score != null" size="small" align="center" style="flex-shrink: 0">
                  <n-tag type="primary" size="small">Combined: {{ r.combined_score.toFixed(4) }}</n-tag>
                  <n-tag v-if="r.vector_score != null" size="small">Vector: {{ r.vector_score.toFixed(4) }}</n-tag>
                  <n-tag v-if="r.bm25_score != null" size="small">BM25: {{ r.bm25_score.toFixed(4) }}</n-tag>
                  <n-tag v-if="r.rerank_score != null" size="small">Rerank: {{ r.rerank_score.toFixed(4) }}</n-tag>
                </n-space>
                <n-text v-else-if="r.score != null" depth="3" style="flex-shrink: 0">
                  Score: {{ r.score.toFixed(4) }}
                </n-text>
              </div>
              <n-space v-if="r.metadata?.judge_round != null || r.metadata?.judge_score != null" size="small" style="margin-bottom: 8px">
                <n-tag v-if="r.metadata?.judge_passed != null" :type="r.metadata.judge_passed ? 'success' : 'error'" size="small">
                  {{ r.metadata.judge_passed ? 'Judge Passed' : 'Judge Rejected' }}
                </n-tag>
                <n-tag v-if="r.metadata?.judge_round != null" size="small">Round {{ r.metadata.judge_round }}</n-tag>
                <n-tag v-if="r.metadata?.judge_alpha != null" size="small">Alpha {{ Number(r.metadata.judge_alpha).toFixed(2) }}</n-tag>
                <n-tag v-if="r.metadata?.judge_score != null" size="small">Judge {{ Number(r.metadata.judge_score).toFixed(3) }}</n-tag>
                <n-tag v-if="r.metadata?.judge_method" size="small">{{ String(r.metadata.judge_method).toUpperCase() }}</n-tag>
                <n-tag
                  v-for="label in r.metadata?.context_labels || []"
                  :key="`${resultKey(r, i)}:${label}`"
                  size="small"
                  type="info"
                >
                  {{ label }}
                </n-tag>
              </n-space>
              <n-alert v-if="r.metadata?.judge_reason" type="info" :show-icon="false" style="margin-bottom: 8px">
                {{ r.metadata.judge_reason }}
              </n-alert>
              <n-card
                v-if="r.metadata?.judge_passed && hasLinkedContext(r)"
                size="small"
                embedded
                style="margin-bottom: 10px"
              >
                <n-text strong style="font-size: 12px">Context Enrichment</n-text>
                <n-text depth="3" style="display: block; font-size: 12px; margin: 4px 0 10px">
                  This chunk passed Judge Agent. Definitions, scope, and exceptions below were attached afterwards from the same treaty source.
                </n-text>
                <n-space vertical :size="8">
                  <div v-for="category in contextCategories" :key="`${resultKey(r, i)}:${category.key}`">
                    <template v-if="r.metadata?.linked_treaty_context?.[category.key]?.length">
                      <n-text strong style="font-size: 12px">{{ category.label }}</n-text>
                      <n-space vertical :size="6" style="margin-top: 4px">
                        <n-card
                          v-for="item in r.metadata.linked_treaty_context[category.key]"
                          :key="item.id"
                          size="small"
                          embedded
                        >
                          <n-text strong style="font-size: 12px">{{ item.section_title }}</n-text>
                          <n-text depth="3" style="display: block; font-size: 12px; margin-top: 4px; white-space: pre-wrap">
                            {{ item.content }}
                          </n-text>
                        </n-card>
                      </n-space>
                    </template>
                  </div>
                </n-space>
              </n-card>
              <n-text style="font-size: 14px; line-height: 1.7; white-space: pre-wrap">{{ r.content }}</n-text>
              <n-collapse v-if="r.metadata && Object.keys(r.metadata).length > 0" style="margin-top: 12px">
                <n-collapse-item title="Metadata">
                  <n-descriptions :column="1" label-placement="left" bordered size="small">
                    <n-descriptions-item v-for="(val, key) in r.metadata" :key="key" :label="key">
                      {{ val }}
                    </n-descriptions-item>
                  </n-descriptions>
                </n-collapse-item>
              </n-collapse>
            </div>
          </div>
        </n-card>
      </n-space>
    </template>

    <template v-if="mode === 'agent'">
      <div class="chat-wrapper">
        <n-grid :cols="2" :x-gap="16" class="agent-workbench">
          <n-gi>
            <n-card size="small" title="Question Packet" class="agent-panel" style="margin-bottom: 16px">
              <n-space vertical :size="10">
                <n-space size="small" wrap>
                  <n-tag size="small" type="success">Uses Core Question</n-tag>
                  <n-tag size="small" type="success">Uses Semantic Explanation</n-tag>
                  <n-tag size="small" type="success">Uses Coding Scheme</n-tag>
                </n-space>
                <n-card size="small" embedded>
                  <n-text strong>Core Question</n-text>
                  <n-text depth="3" style="display: block; margin-top: 6px; white-space: pre-wrap">
                    {{ questionPacket.core_question || 'Not provided' }}
                  </n-text>
                </n-card>
                <n-card size="small" embedded>
                  <n-text strong>Semantic Explanation</n-text>
                  <n-text depth="3" style="display: block; margin-top: 6px; white-space: pre-wrap">
                    {{ questionPacket.semantic_explanation || 'Not provided' }}
                  </n-text>
                </n-card>
                <n-card size="small" embedded>
                  <n-text strong>Coding Scheme</n-text>
                  <n-text depth="3" style="display: block; margin-top: 6px; white-space: pre-wrap">
                    {{ questionPacket.coding_scheme_text || 'Not provided' }}
                  </n-text>
                </n-card>
              </n-space>
            </n-card>
            <n-card size="small" title="Evidence Bundle" class="agent-panel">
              <template v-if="selectedResults.length">
                <n-text depth="3" style="display: block; font-size: 13px; margin-bottom: 12px">
                  Selected validated chunks are bundled with source-linked definitions, scope, and exceptions before they are sent to the answer agents.
                </n-text>
                <n-space style="margin-bottom: 12px" size="small" wrap>
                  <n-tag size="small">Chunks {{ evidenceBundle.validated_chunks.length }}</n-tag>
                  <n-tag size="small" type="info">Definitions {{ evidenceBundle.definitions.length }}</n-tag>
                  <n-tag size="small" type="info">Scope {{ evidenceBundle.scope.length }}</n-tag>
                  <n-tag size="small" type="info">Exceptions {{ evidenceBundle.exceptions.length }}</n-tag>
                  <n-tag v-for="source in evidenceBundle.sources" :key="source" size="small">{{ source }}</n-tag>
                </n-space>
                <n-space vertical :size="10">
                  <n-card
                    v-for="(chunk, index) in evidenceBundle.validated_chunks"
                    :key="`selected-${chunk.id}`"
                    size="small"
                    embedded
                  >
                    <n-space justify="space-between" align="start" style="margin-bottom: 6px">
                      <n-text strong>#{{ index + 1 }}</n-text>
                      <n-text depth="3">{{ chunk.source }} · {{ chunk.section_title }}</n-text>
                    </n-space>
                    <n-text depth="3" style="display: block; font-size: 13px; white-space: pre-wrap">
                      {{ chunk.content }}
                    </n-text>
                    <n-alert v-if="chunk.judge_reason" type="info" :show-icon="false" style="margin-top: 10px">
                      {{ chunk.judge_reason }}
                    </n-alert>
                  </n-card>
                </n-space>
                <n-grid :cols="3" :x-gap="12" style="margin-top: 14px">
                  <n-gi v-for="category in contextCategories" :key="`bundle-${category.key}`">
                    <n-card size="small" embedded>
                      <n-text strong>{{ category.label }}</n-text>
                      <n-space vertical :size="8" style="margin-top: 8px">
                        <template v-if="evidenceBundle[category.key].length">
                          <n-card
                            v-for="item in evidenceBundle[category.key]"
                            :key="item.id"
                            size="small"
                            embedded
                          >
                            <n-text strong style="font-size: 12px">{{ item.section_title }}</n-text>
                            <n-text depth="3" style="display: block; font-size: 12px; margin-top: 4px">
                              {{ item.source }}
                            </n-text>
                            <n-text depth="3" style="display: block; font-size: 12px; margin-top: 6px; white-space: pre-wrap">
                              {{ item.content }}
                            </n-text>
                          </n-card>
                        </template>
                        <n-empty v-else size="small" description="No linked context" />
                      </n-space>
                    </n-card>
                  </n-gi>
                </n-grid>
              </template>
              <n-empty v-else description="Select validated chunks in RAG Search, then move them here for multi-agent answering." />
            </n-card>
          </n-gi>

          <n-gi>
            <n-card size="small" title="Multi-Agent Analysis" class="agent-panel">
              <n-space vertical :size="12">
                <n-text depth="3" style="display: block; font-size: 13px">
                  The evidence bundle is sent to three role-specific answer agents. Their answers and reasons are then synthesized by a final result agent.
                </n-text>
                <n-grid :cols="2" :x-gap="12" :y-gap="12">
                  <n-gi>
                    <n-form-item label="Answer Agent Model">
                      <n-select v-model:value="answerAgentModel" :options="modelOptions" clearable />
                    </n-form-item>
                  </n-gi>
                  <n-gi>
                    <n-form-item label="Boundary Agent Model">
                      <n-select v-model:value="boundaryAgentModel" :options="modelOptions" clearable />
                    </n-form-item>
                  </n-gi>
                  <n-gi>
                    <n-form-item label="Challenge Agent Model">
                      <n-select v-model:value="challengeAgentModel" :options="modelOptions" clearable />
                    </n-form-item>
                  </n-gi>
                  <n-gi>
                    <n-form-item label="Result Agent Model">
                      <n-select v-model:value="resultAgentModel" :options="modelOptions" clearable />
                    </n-form-item>
                  </n-gi>
                </n-grid>
                <n-space justify="space-between" align="center">
                  <n-text depth="3" style="font-size: 12px">
                    Run after you have validated chunks and attached source background context.
                  </n-text>
                  <n-button
                    type="primary"
                    :disabled="!selectedResults.length || multiAgentLoading"
                    :loading="multiAgentLoading"
                    @click="runMultiAgentAnalysis"
                  >
                    Run Multi-Agent Analysis
                  </n-button>
                </n-space>
                <n-alert v-if="multiAgentError" type="error">{{ multiAgentError }}</n-alert>
                <template v-if="multiAgentResult?.analysis">
                  <n-grid :cols="3" :x-gap="12">
                    <n-gi
                      v-for="agentOutput in multiAgentResult.analysis.answer_agents"
                      :key="agentOutput.role"
                    >
                      <n-card size="small" embedded>
                        <n-space justify="space-between" align="center">
                          <n-text strong>{{ agentOutput.title }}</n-text>
                          <n-tag size="small">{{ agentOutput.model_name }}</n-tag>
                        </n-space>
                        <n-text depth="3" style="display: block; font-size: 12px; margin-top: 8px">Position</n-text>
                        <n-text style="display: block; white-space: pre-wrap; margin-top: 4px">{{ agentOutput.position }}</n-text>
                        <n-text depth="3" style="display: block; font-size: 12px; margin-top: 10px">Reason</n-text>
                        <n-text depth="3" style="display: block; white-space: pre-wrap; margin-top: 4px">{{ agentOutput.rationale }}</n-text>
                        <n-space size="small" style="margin-top: 10px" wrap>
                          <n-tag size="small" type="success">Confidence {{ agentOutput.confidence || 'n/a' }}</n-tag>
                          <n-tag size="small">Evidence {{ agentOutput.evidence_used || 'n/a' }}</n-tag>
                        </n-space>
                      </n-card>
                    </n-gi>
                  </n-grid>
                  <n-card size="small" embedded style="margin-top: 12px">
                    <n-space justify="space-between" align="center">
                      <n-text strong>Result Agent</n-text>
                      <n-tag size="small">{{ multiAgentResult.analysis.result_agent.model_name }}</n-tag>
                    </n-space>
                    <n-space size="small" style="margin-top: 10px" wrap>
                      <n-tag type="warning" size="small">Final Code {{ multiAgentResult.analysis.result_agent.final_code || 'n/a' }}</n-tag>
                      <n-tag type="info" size="small">{{ multiAgentResult.analysis.result_agent.final_label || 'No matched label' }}</n-tag>
                    </n-space>
                    <n-text depth="3" style="display: block; font-size: 12px; margin-top: 8px">Final Answer</n-text>
                    <n-text style="display: block; white-space: pre-wrap; margin-top: 4px">
                      {{ multiAgentResult.analysis.result_agent.final_answer }}
                    </n-text>
                    <n-text depth="3" style="display: block; font-size: 12px; margin-top: 10px">Decision Rationale</n-text>
                    <n-text depth="3" style="display: block; white-space: pre-wrap; margin-top: 4px">
                      {{ multiAgentResult.analysis.result_agent.decision_rationale }}
                    </n-text>
                    <n-text depth="3" style="display: block; font-size: 12px; margin-top: 10px">Agreement Summary</n-text>
                    <n-text depth="3" style="display: block; white-space: pre-wrap; margin-top: 4px">
                      {{ multiAgentResult.analysis.result_agent.agreement_summary }}
                    </n-text>
                    <n-tag size="small" type="warning" style="margin-top: 10px">
                      Final Confidence {{ multiAgentResult.analysis.result_agent.final_confidence || 'n/a' }}
                    </n-tag>
                  </n-card>
                </template>
                <n-empty v-else description="Run the analysis to generate role-specific answers and a final synthesis." />
              </n-space>
            </n-card>
          </n-gi>
        </n-grid>

        <div v-if="selectedResults.length" class="selected-context-banner">
          <n-space justify="space-between" align="center">
            <n-text depth="3" style="font-size: 13px">
              {{ selectedResults.length }} selected chunk(s) ready for the agent
            </n-text>
            <n-space>
              <n-button quaternary size="small" @click="clearSelection">Clear</n-button>
              <n-button quaternary size="small" :disabled="!selectedResults.length || multiAgentLoading" @click="runMultiAgentAnalysis">
                Run Multi-Agent Analysis
              </n-button>
              <n-button type="primary" size="small" :loading="importLoading" @click="sendSelectedToAgent">
                Ask Agent With Selected Chunks
              </n-button>
            </n-space>
          </n-space>
        </div>

        <div ref="chatContainer" class="chat-messages">
          <div v-if="chatMessages.length === 0" class="chat-empty">
            <n-empty description="Ask the policy agent any question. It uses RAG to ground its answers in your documents." />
          </div>
          <div v-else class="chat-messages-inner">
            <div
              v-for="(msg, i) in chatMessages"
              :key="i"
              class="chat-bubble"
              :class="msg.role === 'user' ? 'chat-bubble-user' : 'chat-bubble-agent'"
            >
              <div class="chat-bubble-label">{{ msg.role === 'user' ? 'You' : 'Agent' }}</div>
              <div v-html="renderMarkdown(msg.text)" class="chat-bubble-text bubble-text" />
              <div v-if="msg.elapsed" class="chat-bubble-meta">{{ msg.elapsed }}s</div>
            </div>
            <div v-if="agentThinking" class="chat-bubble chat-bubble-agent">
              <div class="chat-bubble-label">Agent</div>
              <n-spin size="small" />
              <n-text depth="3" style="margin-left: 8px">Thinking…</n-text>
            </div>
          </div>
        </div>

        <div class="chat-input-area">
          <n-input
            v-model:value="chatInput"
            type="textarea"
            :rows="2"
            placeholder="Ask the agent… (Ctrl+Enter to send)"
            style="flex: 1"
            @keydown.ctrl.enter="onChat"
            @keydown.meta.enter="onChat"
          />
          <div class="chat-controls">
            <n-space align="center" size="small">
              <n-checkbox v-model:checked="useContext">RAG</n-checkbox>
              <n-select
                v-if="availableModels.length > 0"
                v-model:value="agentModel"
                :options="modelOptions"
                style="min-width: 220px; max-width: 320px"
                size="small"
                clearable
                placeholder="Default model"
              />
            </n-space>
            <n-button type="primary" size="small" :disabled="!chatInput || agentThinking" @click="onChat">
              Send
            </n-button>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup>
import { computed, ref, onMounted, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { queryDocuments, agentQuery, agentQueryWithResults, agentMultiAnalysis, getFeatures, setFeatures, getModels } from '../api.js'
import { marked } from 'marked'

const router = useRouter()
const route = useRoute()
const props = defineProps({ id: String })

const mode = ref('rag')
const questionPacketInput = ref('')
const searchMethod = ref('hybrid')
const topK = ref(5)
const hybridAlpha = ref(0.5)
const scoreThreshold = ref(0.0)
const bypassCache = ref(false)
const useReranking = ref(true)
const useExpansion = ref(true)
const useJudgeAgent = ref(false)
const maxJudgeRounds = ref(3)
const minRelevantChunks = ref(1)
const searching = ref(false)
const searchResults = ref(null)
const searchError = ref('')
const features = ref({ enhanced: false })

const chatMessages = ref([])
const chatInput = ref('')
const agentThinking = ref(false)
const importLoading = ref(false)
const multiAgentLoading = ref(false)
const multiAgentError = ref('')
const multiAgentResult = ref(null)
const useContext = ref(true)
const agentModel = ref('')
const answerAgentModel = ref('')
const boundaryAgentModel = ref('')
const challengeAgentModel = ref('')
const resultAgentModel = ref('')
const availableModels = ref([])
const chatContainer = ref(null)
const selectedMap = ref({})

const initError = ref('')

const methodOptions = [
  { label: 'Hybrid', value: 'hybrid' },
  { label: 'Vector', value: 'vector' },
  { label: 'Keyword', value: 'bm25' },
]
const modelOptions = ref([])
const contextCategories = [
  { key: 'definitions', label: 'Definitions' },
  { key: 'scope', label: 'Scope' },
  { key: 'exceptions', label: 'Exceptions' },
]
const questionPacket = computed(() => parseQuestionPacket(questionPacketInput.value))
const selectedResults = computed(() => Object.values(selectedMap.value))
const evidenceBundle = computed(() => buildEvidenceBundle(selectedResults.value))
const allSelected = computed(() => {
  const results = searchResults.value?.results || []
  return results.length > 0 && results.every((r, i) => selectedMap.value[resultKey(r, i)])
})
const someSelected = computed(() => {
  const results = searchResults.value?.results || []
  const selectedCount = results.filter((r, i) => selectedMap.value[resultKey(r, i)]).length
  return selectedCount > 0 && selectedCount < results.length
})
const judgeSummary = computed(() => {
  const results = searchResults.value?.results || []
  const rounds = results
    .map((r) => Number(r.metadata?.judge_round || 0))
    .filter(Boolean)
  const passedCount = results.filter((r) => r.metadata?.judge_passed === true).length
  const rejectedCount = results.filter((r) => r.metadata?.judge_passed === false).length
  return {
    maxRound: rounds.length ? Math.max(...rounds) : 0,
    passedCount,
    rejectedCount,
  }
})

onMounted(async () => {
  try {
    const f = await getFeatures(props.id)
    features.value = f
    if (f.enhanced) {
      useReranking.value = f.use_reranking
      useExpansion.value = f.use_query_expansion
      useJudgeAgent.value = !!f.use_judge_agent
      maxJudgeRounds.value = f.max_judge_rounds || 3
      minRelevantChunks.value = f.min_relevant_chunks || 1
    }
  } catch (e) {
    initError.value = `Failed to load pipeline features: ${e.message}`
  }

  try {
    const m = await getModels()
    const models = []
    for (const [provider, opts] of Object.entries(m.models || {})) {
      for (const [key, label] of Object.entries(opts)) {
        models.push({ key, label: `${label} (${provider})` })
      }
    }
    availableModels.value = models
    modelOptions.value = models.map((m) => ({ label: m.label, value: m.key }))
    if (models.length > 0 && !agentModel.value) {
      agentModel.value = models[0].key
      answerAgentModel.value = models[0].key
      boundaryAgentModel.value = models[0].key
      challengeAgentModel.value = models[0].key
      resultAgentModel.value = models[0].key
    }
  } catch (e) {
    initError.value = (initError.value ? initError.value + '; ' : '') + `Failed to load models: ${e.message}`
  }

  if (route.query.mode === 'agent') mode.value = 'agent'
  if (route.query.q) {
    chatInput.value = String(route.query.q)
    questionPacketInput.value = String(route.query.q)
  }
})

function renderMarkdown(text) {
  return marked.parse(text || '')
}

function hasLinkedContext(result) {
  const context = result.metadata?.linked_treaty_context || {}
  return ['definitions', 'scope', 'exceptions'].some((key) => (context[key] || []).length)
}

function resultKey(result, index) {
  return result.id || result.metadata?.chunk_id || `${index}:${result.content?.slice(0, 40) || ''}`
}

function isSelected(key) {
  return !!selectedMap.value[key]
}

function toggleSelected(key, result) {
  multiAgentResult.value = null
  multiAgentError.value = ''
  if (selectedMap.value[key]) {
    const next = { ...selectedMap.value }
    delete next[key]
    selectedMap.value = next
  } else {
    selectedMap.value = { ...selectedMap.value, [key]: result }
  }
}

function toggleSelectAll(checked) {
  multiAgentResult.value = null
  multiAgentError.value = ''
  if (!checked) {
    selectedMap.value = {}
    return
  }
  const next = {}
  for (const [i, result] of (searchResults.value?.results || []).entries()) {
    next[resultKey(result, i)] = result
  }
  selectedMap.value = next
}

function clearSelection() {
  selectedMap.value = {}
  multiAgentResult.value = null
  multiAgentError.value = ''
}

function moveSelectedToAgent() {
  mode.value = 'agent'
  nextTick(scrollToBottom)
}

async function onFeatureChange() {
  try {
    const updated = await setFeatures(props.id, {
      use_reranking: useReranking.value,
      use_query_expansion: useExpansion.value,
      use_judge_agent: useJudgeAgent.value,
      max_judge_rounds: maxJudgeRounds.value,
      min_relevant_chunks: minRelevantChunks.value,
    })
    features.value = updated
  } catch (e) {
    useReranking.value = features.value.use_reranking
    useExpansion.value = features.value.use_query_expansion
    useJudgeAgent.value = !!features.value.use_judge_agent
    maxJudgeRounds.value = features.value.max_judge_rounds || 3
    minRelevantChunks.value = features.value.min_relevant_chunks || 1
    searchError.value = `Failed to update features: ${e.message}`
  }
}

async function onSearch() {
  if (!questionPacket.value.core_question) return
  searching.value = true
  searchError.value = ''
  searchResults.value = null
  selectedMap.value = {}
  multiAgentResult.value = null
  multiAgentError.value = ''
  try {
    searchResults.value = await queryDocuments(props.id, {
      query: questionPacket.value.core_question,
      raw_question: questionPacket.value.raw_question,
      semantic_explanation: questionPacket.value.semantic_explanation,
      coding_scheme: questionPacket.value.coding_scheme_text,
      method: searchMethod.value,
      top_k: topK.value,
      hybrid_alpha: hybridAlpha.value,
      score_threshold: scoreThreshold.value,
      bypass_cache: bypassCache.value,
      use_reranking: features.value.enhanced ? useReranking.value : null,
      use_query_expansion: features.value.enhanced ? useExpansion.value : null,
      use_judge_agent: features.value.enhanced ? useJudgeAgent.value : null,
      max_judge_rounds: features.value.enhanced && useJudgeAgent.value ? maxJudgeRounds.value : null,
      min_relevant_chunks: features.value.enhanced && useJudgeAgent.value ? minRelevantChunks.value : null,
    })
  } catch (e) {
    searchError.value = e.message
  } finally {
    searching.value = false
  }
}

async function sendSelectedToAgent() {
  if (!selectedResults.value.length || agentThinking.value) return
  importLoading.value = true
  agentThinking.value = true
  mode.value = 'agent'
  const question = questionPacket.value.core_question || chatInput.value || 'Please summarize the selected chunks.'
  chatMessages.value.push({
    role: 'user',
    text: `Use the selected chunks to answer:\n\n${questionPacket.value.raw_question || question}`,
  })
  await nextTick()
  scrollToBottom()
  try {
    const res = await agentQueryWithResults(props.id, {
      question,
      raw_question: questionPacket.value.raw_question,
      semantic_explanation: questionPacket.value.semantic_explanation,
      coding_scheme: questionPacket.value.coding_scheme_text,
      results: selectedResults.value,
    })
    chatMessages.value.push({
      role: 'assistant',
      text: res.answer,
      elapsed: res.elapsed_seconds,
    })
  } catch (e) {
    chatMessages.value.push({ role: 'assistant', text: `Error: ${e.message}` })
  } finally {
    importLoading.value = false
    agentThinking.value = false
    await nextTick()
    scrollToBottom()
  }
}

async function runMultiAgentAnalysis() {
  if (!selectedResults.value.length || multiAgentLoading.value) return
  multiAgentLoading.value = true
  multiAgentError.value = ''
  multiAgentResult.value = null
  mode.value = 'agent'
  try {
    multiAgentResult.value = await agentMultiAnalysis(props.id, {
      question: questionPacket.value.core_question || chatInput.value || 'Answer the current policy question from the evidence bundle.',
      raw_question: questionPacket.value.raw_question,
      semantic_explanation: questionPacket.value.semantic_explanation,
      coding_scheme: questionPacket.value.coding_scheme_text,
      results: selectedResults.value,
      answer_model_name: answerAgentModel.value || null,
      boundary_model_name: boundaryAgentModel.value || null,
      challenge_model_name: challengeAgentModel.value || null,
      result_model_name: resultAgentModel.value || null,
    })
  } catch (e) {
    multiAgentError.value = e.message
  } finally {
    multiAgentLoading.value = false
  }
}

async function onChat() {
  if (!chatInput.value || agentThinking.value) return
  const text = chatInput.value
  chatInput.value = ''
  chatMessages.value.push({ role: 'user', text })
  agentThinking.value = true
  await nextTick()
  scrollToBottom()

  try {
    const data = {
      question: text,
      raw_question: questionPacket.value.raw_question,
      semantic_explanation: questionPacket.value.semantic_explanation,
      coding_scheme: questionPacket.value.coding_scheme_text,
      top_k: topK.value,
      method: searchMethod.value,
      hybrid_alpha: hybridAlpha.value,
    }
    if (agentModel.value) data.model_name = agentModel.value
    const res = await agentQuery(props.id, data)
    chatMessages.value.push({
      role: 'assistant',
      text: res.answer,
      elapsed: res.elapsed_seconds,
    })
  } catch (e) {
    chatMessages.value.push({ role: 'assistant', text: `Error: ${e.message}` })
  } finally {
    agentThinking.value = false
    await nextTick()
    scrollToBottom()
  }
}

function scrollToBottom() {
  if (chatContainer.value) {
    chatContainer.value.scrollTop = chatContainer.value.scrollHeight
  }
}

function buildEvidenceBundle(results) {
  const bundle = {
    validated_chunks: [],
    definitions: [],
    scope: [],
    exceptions: [],
    sources: [],
  }
  const seenSources = new Set()
  const seenContext = {
    definitions: new Set(),
    scope: new Set(),
    exceptions: new Set(),
  }

  for (const [index, result] of results.entries()) {
    const metadata = result.metadata || {}
    const source = result.source || metadata.source || 'Unknown'
    if (!seenSources.has(source)) {
      seenSources.add(source)
      bundle.sources.push(source)
    }
    bundle.validated_chunks.push({
      id: result.id || metadata.chunk_id || `chunk-${index + 1}`,
      source,
      section_title: metadata.section_title || 'Unknown',
      content: result.content || '',
      judge_reason: metadata.judge_reason || '',
    })

    const linkedContext = metadata.linked_treaty_context || {}
    for (const category of ['definitions', 'scope', 'exceptions']) {
      for (const item of linkedContext[category] || []) {
        const id = item.id || `${category}:${source}:${item.section_title || item.content?.slice(0, 40) || index}`
        if (seenContext[category].has(id)) continue
        seenContext[category].add(id)
        bundle[category].push({
          id,
          source,
          section_title: item.section_title || 'Unknown',
          content: item.content || '',
        })
      }
    }
  }

  return bundle
}

function parseQuestionPacket(input) {
  const raw = (input || '').trim()
  if (!raw) {
    return {
      raw_question: '',
      core_question: '',
      semantic_explanation: '',
      coding_scheme_text: '',
      coding_scheme_lines: [],
    }
  }

  const lines = raw.split(/\r?\n/).map((line) => line.trim())
  const explanationIndex = lines.findIndex((line) => /^explanation\s*:/i.test(line))
  const codingStartIndex = lines.findIndex((line) => /^\d+\s*:\s*/.test(line))

  let questionLines = lines
  let explanationLines = []
  let codingLines = []

  if (explanationIndex >= 0) {
    questionLines = lines.slice(0, explanationIndex)
    if (codingStartIndex > explanationIndex) {
      explanationLines = lines.slice(explanationIndex, codingStartIndex)
      codingLines = lines.slice(codingStartIndex)
    } else {
      explanationLines = lines.slice(explanationIndex)
    }
  } else if (codingStartIndex >= 0) {
    questionLines = lines.slice(0, codingStartIndex)
    codingLines = lines.slice(codingStartIndex)
  }

  const coreQuestion = questionLines
    .join(' ')
    .replace(/^\d+(?:\.\d+)*\.\s*/g, '')
    .replace(/^\[[^\]]+\]\s*/g, '')
    .replace(/\s+/g, ' ')
    .trim()

  const semanticExplanation = explanationLines
    .join('\n')
    .replace(/^explanation\s*:/i, '')
    .trim()

  return {
    raw_question: raw,
    core_question: coreQuestion || raw,
    semantic_explanation: semanticExplanation,
    coding_scheme_text: codingLines.join('\n').trim(),
    coding_scheme_lines: codingLines.filter(Boolean),
  }
}
</script>

<style scoped>
.chat-wrapper {
  display: flex;
  flex-direction: column;
  height: calc(100vh - 130px);
}

.agent-workbench {
  margin-bottom: 12px;
}

.agent-panel {
  min-height: 220px;
}

.chat-messages {
  flex: 1;
  overflow-y: auto;
  padding: 16px 0;
}

.chat-empty {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 100%;
}

.chat-messages-inner {
  max-width: 780px;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.chat-bubble {
  padding: 12px 16px;
  border-radius: 8px;
  max-width: 85%;
}

.chat-bubble-user {
  align-self: flex-end;
  background: var(--n-color-primary);
  color: #fff;
}

.chat-bubble-agent {
  align-self: flex-start;
}

.chat-bubble-label {
  font-size: 11px;
  font-weight: 600;
  text-transform: uppercase;
  margin-bottom: 4px;
  opacity: 0.6;
}

.chat-bubble-text {
  font-size: 14px;
  line-height: 1.6;
}

.chat-bubble-meta {
  font-size: 11px;
  opacity: 0.5;
  margin-top: 4px;
}

.selected-context-banner {
  max-width: 780px;
  margin: 0 auto 12px;
  width: 100%;
  padding: 10px 12px;
  border: 1px solid rgba(128, 128, 128, 0.2);
  border-radius: 10px;
}

.chat-input-area {
  flex-shrink: 0;
  padding: 16px 0 0;
  border-top: 1px solid rgba(128, 128, 128, 0.2);
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-width: 780px;
  margin: 0 auto;
  width: 100%;
}

.chat-controls {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
</style>
