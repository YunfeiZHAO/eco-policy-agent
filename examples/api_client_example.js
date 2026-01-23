#!/usr/bin/env node
/**
 * JavaScript/Node.js client example for Eco-Policy-Agent REST API.
 *
 * Demonstrates how to use the REST API from JavaScript.
 */

const fs = require('fs');
const FormData = require('form-data');
const fetch = require('node-fetch');
const path = require('path');


class EcoPolicyAgentClient {
    /**
     * Initialize the client.
     * @param {string} baseUrl - Base URL of the API server
     * @param {number} timeout - Request timeout in milliseconds
     */
    constructor(baseUrl = 'http://localhost:8000', timeout = 300000) {
        this.baseUrl = baseUrl.replace(/\/$/, '');
        this.timeout = timeout;
    }

    /**
     * Make an API request.
     * @param {string} method - HTTP method
     * @param {string} endpoint - API endpoint
     * @param {Object} options - Request options
     * @returns {Promise<Object>} Response JSON
     */
    async request(method, endpoint, options = {}) {
        const url = `${this.baseUrl}${endpoint}`;
        const opts = {
            method,
            timeout: this.timeout,
            ...options,
        };

        const response = await fetch(url, opts);

        if (!response.ok) {
            const error = await response.text();
            throw new Error(`HTTP ${response.status}: ${error}`);
        }

        return response.json();
    }

    /**
     * Check API health.
     * @returns {Promise<Object>} Health check response
     */
    async health() {
        return this.request('GET', '/health');
    }

    /**
     * Get system status.
     * @returns {Promise<Object>} System status
     */
    async status() {
        return this.request('GET', '/api/v1/status');
    }

    /**
     * Get current configuration.
     * @returns {Promise<Object>} Configuration
     */
    async config() {
        return this.request('GET', '/api/v1/config');
    }

    /**
     * Execute a query.
     * @param {string} query - Query text
     * @param {Object} options - Query options
     * @returns {Promise<Object>} Query results
     */
    async query(query, options = {}) {
        const payload = {
            query,
            top_k: options.topK || 5,
            search_method: options.searchMethod || 'hybrid',
            use_cache: options.useCache !== false,
            explain: options.explain || false,
        };

        if (options.alpha !== undefined) {
            payload.alpha = options.alpha;
        }

        return this.request('POST', '/api/v1/query', {
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });
    }

    /**
     * Index documents.
     * @param {string[]} filePaths - List of file paths
     * @param {Object} options - Indexing options
     * @returns {Promise<Object>} Indexing result
     */
    async index(filePaths, options = {}) {
        const payload = {
            file_paths: filePaths,
            chunking_strategy: options.chunkingStrategy || 'recursive',
            chunk_size: options.chunkSize || 1000,
            chunk_overlap: options.chunkOverlap || 200,
        };

        return this.request('POST', '/api/v1/index', {
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });
    }

    /**
     * Upload and index a document.
     * @param {string} filePath - Path to file
     * @returns {Promise<Object>} Upload result
     */
    async upload(filePath) {
        const form = new FormData();
        form.append('file', fs.createReadStream(filePath));

        return this.request('POST', '/api/v1/upload', {
            headers: form.getHeaders(),
            body: form,
        });
    }

    /**
     * Clear all indexed documents.
     * @returns {Promise<Object>} Clear result
     */
    async clearIndex() {
        return this.request('DELETE', '/api/v1/index');
    }

    /**
     * Get metrics in Prometheus format.
     * @returns {Promise<string>} Metrics text
     */
    async metrics() {
        const response = await fetch(`${this.baseUrl}/metrics`);
        return response.text();
    }
}


/**
 * Example usage.
 */
async function main() {
    const client = new EcoPolicyAgentClient('http://localhost:8000');

    console.log('='.repeat(70));
    console.log('Eco-Policy-Agent JavaScript Client Example');
    console.log('='.repeat(70));

    // Health check
    console.log('\n1. Health Check');
    console.log('-'.repeat(70));
    const health = await client.health();
    console.log(`Status: ${health.status}`);
    console.log(`Checks: ${JSON.stringify(health.checks, null, 2)}`);

    // System status
    console.log('\n2. System Status');
    console.log('-'.repeat(70));
    const status = await client.status();
    console.log(`Status: ${status.status}`);
    console.log(`Version: ${status.version}`);
    console.log(`Documents indexed: ${status.documents_indexed}`);
    console.log(`Chunks indexed: ${status.chunks_indexed}`);
    console.log(`Uptime: ${status.uptime_seconds.toFixed(2)} seconds`);

    // Configuration
    console.log('\n3. Configuration');
    console.log('-'.repeat(70));
    const config = await client.config();
    console.log(`Embedding model: ${config.embedding_model}`);
    console.log(`Chunk size: ${config.chunk_size}`);
    console.log(`Cache enabled: ${config.use_cache}`);

    // Check if documents are indexed
    if (status.documents_indexed === 0) {
        console.log('\n⚠️  No documents indexed.');
        console.log('   Please index documents first using:');
        console.log('   await client.index(["data/raw/document.pdf"])');
        return;
    }

    // Query examples
    console.log('\n4. Query Examples');
    console.log('-'.repeat(70));

    const queries = [
        'tariff elimination',
        'dispute resolution',
        'intellectual property',
    ];

    for (const queryText of queries) {
        console.log(`\nQuery: ${queryText}`);

        const start = Date.now();
        const results = await client.query(queryText, { topK: 3 });
        const elapsed = (Date.now() - start) / 1000;

        console.log(`Results: ${results.count}`);
        console.log(`Duration: ${results.duration_seconds.toFixed(3)}s`);
        console.log(`Cached: ${results.cached || false}`);

        if (results.results && results.results.length > 0) {
            console.log('\nTop result:');
            const top = results.results[0];
            console.log(`  Score: ${top.score.toFixed(3)}`);
            console.log(`  Source: ${top.metadata?.source || 'N/A'}`);
            console.log(`  Preview: ${top.content.substring(0, 100)}...`);
        }
    }

    // Metrics
    console.log('\n5. Metrics (Prometheus format)');
    console.log('-'.repeat(70));
    const metrics = await client.metrics();
    console.log(metrics.substring(0, 500) + (metrics.length > 500 ? '...' : ''));

    console.log('\n' + '='.repeat(70));
    console.log('✅ Example complete!');
    console.log('='.repeat(70));
}


// Run example
if (require.main === module) {
    main().catch(console.error);
}


module.exports = EcoPolicyAgentClient;
