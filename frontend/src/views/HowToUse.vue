<template>
  <div>
    <n-space justify="space-between" align="start" style="margin-bottom: 24px">
      <div>
        <n-text tag="h2" class="page-title">How to Use the Agent Framework</n-text>
        <n-text depth="3" class="page-subtitle">
          Eco Workforce turns long documents into evidence-backed structured variables. It is not limited to digital trade agreements: it can support policy, legal, regulatory, institutional, and other long-form text analysis where users need to find relevant evidence and make transparent coding decisions.
        </n-text>
      </div>
    </n-space>

    <n-grid :cols="1" :y-gap="16">
      <n-gi>
        <n-card title="What the agent is for">
          <n-grid :cols="2" :x-gap="16" :y-gap="16" responsive="screen">
            <n-gi v-for="capability in capabilities" :key="capability.title">
              <div class="plain-section">
                <n-text strong>{{ capability.title }}</n-text>
                <n-text depth="3" class="body-text">{{ capability.description }}</n-text>
              </div>
            </n-gi>
          </n-grid>
        </n-card>
      </n-gi>

      <n-gi>
        <n-card title="Workflow architecture">
          <n-steps vertical :current="6" status="process">
            <n-step
              v-for="step in architecture"
              :key="step.title"
              :title="step.title"
              :description="step.description"
            />
          </n-steps>
        </n-card>
      </n-gi>
    </n-grid>
  </div>
</template>

<script setup>
const capabilities = [
  {
    title: 'Find evidence in long text',
    description: 'Search large document collections and surface the passages most relevant to a research question or coding rule.',
  },
  {
    title: 'Assess evidence quality',
    description: 'Separate candidate retrieval from evidence validation by asking a Relevance Agent to score relevance, sufficiency, and key points.',
  },
  {
    title: 'Create structured variables',
    description: 'Convert textual evidence into yes/no, limited/unclear, multi-class, or custom structured outputs with explicit reasoning.',
  },
  {
    title: 'Audit agent decisions',
    description: 'Keep the reasoning path visible through retrieved chunks, relevance assessment, judge outputs, final synthesis, and saved history.',
  },
]

const architecture = [
  {
    title: '1. Decompose Agent',
    description: 'Parses raw input into a core question, explanation, and optional coding scheme so downstream agents share the same target.',
  },
  {
    title: '2. Retriever',
    description: 'Uses hybrid retrieval, including vector search and BM25, to collect candidate evidence chunks from the selected database.',
  },
  {
    title: '3. Relevance Agent',
    description: 'Screens each new retrieval candidate once and requests missing originals. A fixed search plan continues beyond the first supporting provision. Supplements go directly to Judges for joint assessment.',
  },
  {
    title: '4. Judge Agents',
    description: 'Run in parallel and evaluate the validated evidence from complementary perspectives. Each judge can use its own model and prompt.',
  },
  {
    title: '5. Result Agent',
    description: 'Synthesizes judge outputs without simple majority voting, assigns the final variable or code, and explains confidence and uncertainty.',
  },
  {
    title: '6. Validation and History',
    description: 'Lets users inspect, save, and revisit runs so coding decisions remain reviewable and reusable.',
  },
]
</script>

<style scoped>
.page-title {
  display: block;
  font-size: 22px;
  font-weight: 600;
  margin: 0 0 6px;
}

.page-subtitle {
  display: block;
  max-width: 860px;
  font-size: 14px;
  line-height: 1.6;
}

.body-text {
  display: block;
  font-size: 14px;
  line-height: 1.6;
}

.plain-section {
  height: 100%;
}

</style>
