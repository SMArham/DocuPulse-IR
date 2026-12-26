"""
Corpus Generator (Stage 1).
Generates 120 distinct multi-sentence .txt files (doc_001.txt to doc_120.txt)
across 6 Computer Science domains:
  1. Databases
  2. Information Retrieval
  3. Cybersecurity
  4. Artificial Intelligence
  5. Cloud Computing
  6. Software Engineering
"""

import os

DOMAIN_TOPICS = {
    "Databases": [
        ("B-Tree Indexing", "b-tree", "balanced tree pointers allow logarithmic disk block lookups"),
        ("ACID Transactions", "transaction", "atomicity consistency isolation durability protect concurrent updates"),
        ("Query Optimization", "optimizer", "cost-based execution plans select efficient join algorithms"),
        ("Normalization", "normal", "functional dependencies eliminate redundant anomalies across relations"),
        ("Write-Ahead Logging", "wal", "sequential log records guarantee crash recovery before page flushes"),
        ("Hash Partitioning", "hash", "bucketed hash functions distribute tuples evenly across storage shards"),
        ("MVCC Concurrency", "mvcc", "snapshot isolation lets readers proceed without blocking writers"),
        ("Materialized Views", "materialized", "precomputed query aggregates accelerate analytical reporting workloads"),
        ("Foreign Key Integrity", "referential", "cascading constraints preserve valid links between parent and child rows"),
        ("Deadlock Detection", "deadlock", "wait-for graphs identify circular lock cycles and abort victims"),
        ("Columnar Storage", "columnar", "compression of homogeneous attribute vectors speeds up aggregations"),
        ("Buffer Pool Manager", "buffer", "least-recently-used page replacement minimizes physical disk reads"),
        ("Distributed Consensus", "raft", "leader election and log replication keep database replicas synchronized"),
        ("Spatial R-Tree Index", "spatial", "minimum bounding rectangles organize multidimensional geographic coordinates"),
        ("NoSQL Document Stores", "document", "flexible schema collections store nested hierarchical records"),
        ("Two-Phase Locking", "locking", "shared and exclusive locks enforce serializable transaction schedules"),
        ("Bitmap Indexing", "bitmap", "compact bit arrays evaluate low-cardinality predicates rapidly"),
        ("Database Sharding", "sharding", "horizontal partitioning scales write throughput across cluster nodes"),
        ("Trigger Automation", "trigger", "event-driven procedures audit sensitive table modifications automatically"),
        ("Checkpoint Recovery", "checkpoint", "periodic dirty-page flushes bound redo replay time after restarts"),
    ],
    "Information Retrieval": [
        ("Inverted Index Structures", "inverted", "postings lists map vocabulary terms directly to matching document identifiers"),
        ("TF-IDF Term Weighting", "tfidf", "term frequency balanced by inverse document frequency highlights discriminative words"),
        ("Boolean Retrieval Model", "boolean", "conjunctive and disjunctive set intersections filter exact keyword matches"),
        ("Vector Space Ranking", "cosine", "cosine similarity measures the angle between normalized query and document vectors"),
        ("Stop-Word Elimination", "stopword", "removing high-frequency function words shrinks index size and noise"),
        ("Document Surrogates", "surrogate", "concise summaries and extracted keywords represent full texts efficiently"),
        ("BM25 Relevance Scoring", "bm25", "term saturation and length normalization improve ranking on long documents"),
        ("Phrase Query Processing", "positional", "word offset lists verify that adjacent query terms appear in order"),
        ("Stemming & Lemmatization", "stemming", "reducing morphological variants groups related word forms together"),
        ("Precision and Recall", "precision", "evaluation metrics quantify retrieval accuracy and coverage against relevance judgments"),
        ("Query Expansion", "expansion", "adding related synonyms bridges the vocabulary gap in short searches"),
        ("Skip Pointers Optimization", "skip", "shortcut pointers inside postings lists accelerate list intersections"),
        ("Zipf Law Distribution", "zipf", "word frequencies follow a power-law curve across natural language corpora"),
        ("Web Crawler Architecture", "crawler", "frontier queues schedule polite breadth-first fetching of hypertext pages"),
        ("PageRank Link Analysis", "pagerank", "eigenvector centrality scores authority from incoming hyperlink graphs"),
        ("Snippet Highlighting", "snippet", "contextual windows around matched terms help users judge relevance quickly"),
        ("Faceted Search Navigation", "faceted", "metadata filters let users narrow large result sets interactively"),
        ("Spell Correction Edit Distance", "levenshtein", "minimum character edits suggest likely alternatives for misspelled queries"),
        ("Index Compression", "gap", "delta encoding of sorted document identifiers reduces storage footprint"),
        ("Federated Search", "federated", "merged rankings combine results from heterogeneous remote repositories"),
    ],
    "Cybersecurity": [
        ("Symmetric AES Encryption", "aes", "block ciphers transform plaintext into ciphertext using shared secret keys"),
        ("Public Key Cryptography", "rsa", "asymmetric key pairs enable secure key exchange and digital signatures"),
        ("SQL Injection Defense", "injection", "parameterized prepared statements prevent untrusted input from altering queries"),
        ("Zero Trust Architecture", "zerotrust", "continuous verification authenticates every user and device regardless of network"),
        ("Intrusion Detection Systems", "intrusion", "packet inspection engines flag anomalous traffic patterns in real time"),
        ("Multi-Factor Authentication", "mfa", "combining passwords with hardware tokens blocks credential stuffing attacks"),
        ("Cross-Site Scripting XSS", "xss", "output encoding neutralizes malicious scripts injected into web pages"),
        ("TLS Handshake Protocol", "tls", "ephemeral session keys encrypt transport traffic between browsers and servers"),
        ("Password Hashing with Argon2", "hashing", "salted memory-hard derivations resist brute-force GPU cracking attempts"),
        ("Role-Based Access Control", "rbac", "least-privilege permissions restrict resources to authorized organizational roles"),
        ("Ransomware Mitigation", "ransomware", "immutable offline backups allow restoration without paying extortion demands"),
        ("Firewall Packet Filtering", "firewall", "stateful rules inspect ports and protocols at network perimeters"),
        ("Vulnerability Scanning", "vulnerability", "automated audits detect unpatched software libraries and misconfigurations"),
        ("Security Information SIEM", "siem", "centralized log correlation surfaces coordinated multi-stage threats"),
        ("Buffer Overflow Protection", "overflow", "stack canaries and address randomization block memory corruption exploits"),
        ("Phishing Awareness", "phishing", "email authentication protocols verify sender domains against spoofing"),
        ("API Rate Limiting", "ratelimit", "token bucket throttling defends endpoints against denial-of-service floods"),
        ("Certificate Authority PKI", "certificate", "signed x509 chains establish trust in server identities online"),
        ("Forensic Disk Imaging", "forensics", "bit-stream copies preserve volatile evidence with cryptographic hashes"),
        ("Secure Software Lifecycle", "devsecops", "static analysis gates catch flaws before code reaches production"),
    ],
    "Artificial Intelligence": [
        ("Neural Network Backpropagation", "backpropagation", "gradient descent updates layer weights to minimize prediction loss"),
        ("Transformer Self-Attention", "transformer", "attention heads capture long-range dependencies across sequence tokens"),
        ("Decision Tree Classifiers", "decision", "information gain splits feature spaces into interpretable rules"),
        ("Random Forest Ensembles", "ensemble", "bagging multiple decorrelated trees reduces variance and overfitting"),
        ("K-Means Clustering", "clustering", "centroid assignments group unlabeled data points by Euclidean proximity"),
        ("Reinforcement Learning", "reinforcement", "agents maximize cumulative reward through trial-and-error environment interaction"),
        ("Convolutional Vision Models", "convolutional", "spatial filter kernels extract edges and textures from image matrices"),
        ("Support Vector Machines", "svm", "maximum-margin hyperplanes separate classes in high-dimensional spaces"),
        ("Natural Language Embeddings", "embeddings", "dense vectors encode semantic similarity between words and sentences"),
        ("Hyperparameter Tuning", "hyperparameter", "cross-validation searches optimal learning rates and regularization strengths"),
        ("Gradient Boosting Trees", "boosting", "sequential weak learners correct residual errors from prior iterations"),
        ("Anomaly Detection Autoencoders", "autoencoder", "reconstruction error flags unusual outliers in sensor telemetry"),
        ("Bayesian Inference", "bayesian", "posterior beliefs update continuously as new observational evidence arrives"),
        ("Principal Component Analysis", "pca", "orthogonal projections reduce feature dimensionality while preserving variance"),
        ("Transfer Learning", "transfer", "pretrained representations adapt rapidly to specialized downstream tasks"),
        ("Explainable AI SHAP", "explainability", "feature attribution values clarify why a model produced a prediction"),
        ("Recurrent Sequence Models", "recurrent", "hidden state loops process temporal dependencies in time series"),
        ("Generative Adversarial Nets", "gan", "competing generator and discriminator networks synthesize realistic samples"),
        ("Model Quantization", "quantization", "lower-precision arithmetic shrinks neural weights for edge deployment"),
        ("Active Learning Loops", "active", "uncertainty sampling prioritizes the most informative examples for labeling"),
    ],
    "Cloud Computing": [
        ("Container Orchestration", "kubernetes", "declarative pod scheduling automates scaling and self-healing across clusters"),
        ("Serverless Functions", "serverless", "event-triggered compute scales to zero when no requests arrive"),
        ("Object Storage Buckets", "object", "replicated key-value blobs store unstructured media durably across zones"),
        ("Infrastructure as Code", "terraform", "versioned templates provision repeatable cloud networks and virtual machines"),
        ("Content Delivery Networks", "cdn", "edge caching nodes serve static assets close to end users"),
        ("Load Balancing Strategies", "loadbalancer", "health-checked reverse proxies distribute incoming traffic across healthy instances"),
        ("Auto-Scaling Groups", "autoscaling", "metric thresholds dynamically add or remove compute capacity on demand"),
        ("Microservices Communication", "microservices", "lightweight asynchronous queues decouple independently deployable services"),
        ("Service Mesh Proxies", "servicemesh", "sidecar proxies handle mutual encryption retries and observability"),
        ("Multi-Region Replication", "multiregion", "active-active deployments survive regional outages with low latency"),
        ("Virtual Private Cloud", "vpc", "isolated software-defined subnets control ingress and egress routing"),
        ("Distributed Tracing", "tracing", "correlation identifiers track request latency across service boundaries"),
        ("Spot Instance Scheduling", "spot", "fault-tolerant batch jobs utilize spare cloud capacity at lower cost"),
        ("Cloud IAM Policies", "iam", "fine-grained identity policies govern programmatic access to cloud resources"),
        ("Message Broker Kafka", "kafka", "partitioned commit logs stream high-throughput telemetry events reliably"),
        ("Managed Database Clusters", "managed", "automated backups and read replicas simplify relational operations"),
        ("Blue-Green Deployments", "bluegreen", "parallel production environments enable instant zero-downtime rollbacks"),
        ("FinOps Cost Optimization", "finops", "right-sizing instances and lifecycle rules eliminate idle cloud spend"),
        ("Edge Computing Gateways", "edge", "local preprocessing filters IoT streams before cloud synchronization"),
        ("Disaster Recovery Drills", "recovery", "automated failover tests validate recovery point and time objectives"),
    ],
    "Software Engineering": [
        ("Agile Sprint Planning", "agile", "iterative time-boxed cycles deliver working increments with stakeholder feedback"),
        ("Test-Driven Development", "tdd", "writing failing unit tests first guides clean modular interfaces"),
        ("Continuous Integration CI", "ci", "automated build and test pipelines validate every commit immediately"),
        ("Clean Architecture Layers", "architecture", "dependency inversion keeps business rules independent of frameworks"),
        ("Design Patterns Factory", "factory", "creational abstractions encapsulate object instantiation logic cleanly"),
        ("Git Branching Workflows", "git", "feature branches and pull requests organize collaborative code reviews"),
        ("RESTful API Design", "rest", "stateless resource endpoints use standard HTTP verbs and status codes"),
        ("Code Refactoring Practices", "refactoring", "incremental structural improvements reduce technical debt without changing behavior"),
        ("Dependency Injection", "injection", "passing collaborators externally simplifies unit mocking and decoupling"),
        ("Static Code Analysis", "linter", "automated style and complexity checks catch subtle bugs early"),
        ("Integration Testing", "integration", "end-to-end suites verify contracts between services and databases"),
        ("Observability & Logging", "logging", "structured JSON logs speed up root-cause debugging in production"),
        ("Semantic Versioning", "semver", "major minor patch numbers communicate breaking API changes clearly"),
        ("Feature Flag Toggles", "featureflag", "runtime switches decouple code deployment from user rollout"),
        ("Pair Programming", "pair", "collaborative coding improves knowledge sharing and design quality"),
        ("Requirement Traceability", "requirements", "linking user stories to test cases ensures complete specification coverage"),
        ("Memory Profiling", "profiling", "heap snapshots uncover allocation bottlenecks and reference leaks"),
        ("Graceful Error Handling", "exceptions", "explicit fallback paths keep applications resilient under partial failures"),
        ("API Documentation OpenAPI", "openapi", "machine-readable schemas keep client SDKs synchronized with servers"),
        ("Technical Debt Management", "debt", "dedicated maintenance sprints prevent legacy modules from slowing delivery"),
    ],
}


def generate_corpus_docs(count=120):
    """
    Build `count` (default 120) distinct multi-sentence document dicts in memory
    (no redundant per-user .txt duplication on disk).
    """
    generated = []
    idx = 1

    for domain, topics in DOMAIN_TOPICS.items():
        for title, focus_kw, detail in topics:
            if idx > count:
                break
            doc_id = f"doc_{idx:03d}"
            filename = f"{doc_id}.txt"

            content = (
                f"{title} is a core concept in {domain} where {detail}. "
                f"Modern engineering teams rely on {focus_kw} mechanisms to improve system reliability, "
                f"throughput, and maintainability across large-scale workloads. "
                f"By carefully designing {focus_kw} workflows and benchmarking edge cases, "
                f"practitioners ensure predictable performance under heavy demand. "
                f"Furthermore, integrating {title.lower()} with automated monitoring helps teams "
                f"diagnose bottlenecks early in {domain} applications."
            )

            generated.append({
                "doc_id": doc_id,
                "filename": filename,
                "filepath": f"generated://{filename}",
                "text": content,
            })
            idx += 1

        if idx > count:
            break

    return generated


def generate_corpus(output_dir, count=120):
    """
    Generate `count` (default 120) distinct multi-sentence .txt files on disk
    named doc_001.txt through doc_120.txt in `output_dir`.
    """
    os.makedirs(output_dir, exist_ok=True)
    generated = generate_corpus_docs(count=count)
    for doc in generated:
        filepath = os.path.join(output_dir, doc["filename"])
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(doc["text"])
        doc["filepath"] = filepath
    return generated


def load_txt_folder(folder_path):
    """
    Load all .txt files from a custom local folder path.
    Assigns sequential doc_ids (doc_001, doc_002, ...) sorted by filename.
    """
    if not os.path.isdir(folder_path):
        raise FileNotFoundError(f"Folder not found: {folder_path}")

    txt_files = sorted(
        f for f in os.listdir(folder_path)
        if f.lower().endswith(".txt") and os.path.isfile(os.path.join(folder_path, f))
    )

    docs = []
    for idx, fname in enumerate(txt_files, start=1):
        fpath = os.path.join(folder_path, fname)
        with open(fpath, "r", encoding="utf-8", errors="replace") as f:
            text = f.read()
        docs.append({
            "doc_id": f"doc_{idx:03d}",
            "filename": fname,
            "filepath": fpath,
            "text": text,
        })

    return docs
