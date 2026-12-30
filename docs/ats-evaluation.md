# How resume-matcher-ats (Classic) ranks resumes

[Install the app](../README.md#run-locally) · [Run the experiments](../evals/ats/README.md) · [View the metrics](results/metrics.json) · [Check the inputs](results/manifest.json)

Resume 3 has the highest similarity to the front-end job in our sample. It finishes third. Resume 2 takes first place because it covers five of the six skill criteria. Resume 3 covers three.

That difference is the reason we built the report. Anyone reviewing a ranking should be able to check the arithmetic, read the evidence and challenge the result. We also wanted to know how often the order agreed with human reviewers and how long someone would have to wait for a folder of 100 resumes.

## What we learned

| Question | Finding | What it means for the app |
| --- | --- | --- |
| Which method came closest to the reviewers’ rankings? | BM25 scored 0.854 on NDCG@5. The ATS scored 0.747. | The reviewers ranked jobs for a resume. We still need judgments in the direction the app uses. |
| Can we turn the score into a fit label? | The experimental thresholds marked 34 of 51 “No Fit” pairs as “Good Fit.” | We kept the numerical score and the evidence. The app assigns no fit labels. |
| Which part took the longest? | One job and 100 parsed PDFs took 54.70 seconds to rank and open. A detail took 4.44 milliseconds at the median. | The next performance experiment should focus on reusing resume vectors when the job changes. |

## What changed in the app

The earlier interface exposed several comparison methods and showed up to ten results. We brought the review into one report. Choose **Folder** to rank a pool of 1–100 resumes for each of 1–20 jobs, or choose **Paste text** for a single pair. Both paths call the same ranker.

![The folder picker expects one parent directory with Jobs and Resumes subfolders.](images/choose-folder.png)

The app gives each resume a number based on its file path. The number stays with the file when its rank changes. With multiple resumes, the first row explains its lead over the runner-up. Every other row explains its gap to the leader. **Save JSON** exports the current job number, resume numbers, positions, component scores and keyword counts. It leaves names and text out of the download.

In this synthetic test we put the only resume mentioning Python, SQL and Docker in file 63. The remaining 99 contained the same sentence about Java. Resume 63 led with 98.12. The others tied at 25.19 and stayed in file order. Switching to a job that required Java moved Resume 1 to the top. This check shows how the interface handles changes of job, ties and stable file numbers.

![The synthetic 100-resume folder. Resume 63 ranks first, followed by the tied Java examples in file order.](images/hundred.png)

### Why Resume 2 ranks first for the front-end job

Select the bundled [Data folder](../Data) to reproduce this table. The **Skills** column measures coverage of the job’s recognized criteria. The **Similarity** column compares the full job description with eligible resume text. Both use a 100-point scale.

| Rank | Resume | File | Skills | Similarity | Shared keywords | Weighted score |
| ---: | ---: | --- | ---: | ---: | ---: | ---: |
| 1 | 2 | `barry_allen_fe.pdf` | 83.33% | 82.90 | 31 | **83.20** |
| 2 | 5 | `john_doe.pdf` | 83.33% | 81.40 | 27 | 82.75 |
| 3 | 3 | `bruce_wayne_fullstack.pdf` | 50.00% | 83.26 | 29 | 59.98 |
| 4 | 1 | `alfred_pennyworth_pm.pdf` | 50.00% | 79.59 | 26 | 58.88 |
| 5 | 4 | `harvey_dent_mle.pdf` | 16.67% | 79.28 | 15 | 35.45 |

The [skill matcher](../src/resume_matcher/matching.py) credits HTML5 and CSS3 for HTML and CSS. Resume 2 also mentions JavaScript and Git. React satisfies the single “React, Vue or Angular” requirement. That leaves jQuery missing. Five out of six gives 83.33% coverage.

The [ranker](../src/resume_matcher/ranking.py) gives skills 70% of the weight and similarity 30%. For Resume 2, `0.70 × 83.33 + 0.30 × 82.90 ≈ 83.20`. Resume 5 has the same coverage. The 1.50-point gap in similarity gives Resume 2 its 0.45-point lead. Resume 4 covers only one criterion, so even a similarity of 79.28 leaves it in fifth place.

![The five bundled resumes in the report, with the score breakdown for Resume 2.](images/front-end-ranking.png)

### Why a highlighted term can earn zero credit

Choose **Paste text**. Enter these two lines in the job description.

```text
Required: Python and SQL.
Preferred: Docker.
```

Paste the following resume and select **Create report**.

```text
I built Python tools for SQL reporting.
No experience with Docker.
```

![The job and resume entered in Paste text mode.](images/paste-text.png)

The report highlights three terms on both sides. It flags the denial about Docker for review. Python and SQL satisfy both required criteria. The required group carries 80% of coverage and the preferred group carries 20%, so coverage is 80%. With similarity at 92.58, the weighted score is **83.77**.

<img src="images/keyword-evidence.png" alt="The report highlights Python, SQL and Docker in both texts and puts Docker under review." width="440">

The keyword count measures distinct shared words after filtering common words and numbers. Repeating a word adds nothing. The count has no separate weight. If the job contains only one group of criteria, that group carries all the skill weight. If the matcher recognizes no criteria at all, the report shows a dash for coverage and uses similarity alone.

## How the report works

We traced both input paths through the code graph. The final index covered 60 files, 841 nodes and 1,872 edges. We checked the event handlers and worker calls against the source. The key boundary was between scoring the whole pool and explaining one pair. We kept the existing scoring formula. The app now builds the evidence view only when a reader opens a row.

1. [Session state](../revisited/state.py) sorts file paths in natural order and uses four readers to parse the folder. It ranks the first job immediately and each additional job when someone opens it. A return visit to a job reuses its ranking.
2. [ResumeMatcher.rank](../src/resume_matcher/matcher.py) uses [evidence filters](../src/resume_matcher/matching.py) to remove contact details, headers, footers, requirements, references and some common phrases from job postings. The encoder sees each distinct evidence line once per resume.
3. The [local encoder](../src/resume_matcher/similarity/embeddings.py) splits long text into windows of up to 510 content tokens. It uses the normalized first-token vector from each window. The ranker averages the window vectors per document, then uses Qdrant in memory to compute cosine similarity. It multiplies by 100 and floors negative scores at zero.
4. The [report builder](../revisited/presentation.py) takes the sorted scores, counts overlap for every row and builds highlights and explanations for the selected pair. Opening another row reuses the scores.

The [pipeline diagram](../PIPELINE.txt) follows one request. The [method notes](../METHOD.md) describe parsing limits, aliases, manual criteria and the historical noun comparison. That comparison remains available from the command line and contributes nothing to the ranking above.

## How we chose the data

The two local files gave us plenty of jobs and resumes, but no judgments connecting the two. We needed separate datasets for ranking quality, score thresholds and runtime. The [reproduction guide](../evals/ats/README.md) lists the commands for each experiment.

| Source | Why we used it | What we used |
| --- | --- | --- |
| [Bundled examples](../Data) | Check the actual report against examples readers can open | Four job descriptions and five resumes |
| [Vanetik and Kogan’s vacancy rankings](https://github.com/NataliaVanetik/vacancy-resume-matching-dataset) | Compare predicted orders with two reviewers | 30 CVs, the same five jobs and 58 valid rankings |
| [Resume Job Description Fit](https://huggingface.co/datasets/cnamuangtoun/resume-job-description-fit) | Test whether two cutoffs recover the three supplied labels | 60 calibration pairs from 6,241 training rows and 100 of 1,759 test pairs |
| [DataStax LinkedIn listings](https://huggingface.co/datasets/datastax/linkedin_job_listings) and [Kaggle Resume Dataset](https://www.kaggle.com/datasets/snehaanbhawal/resume-dataset) | Time retrieval and one realistic folder workload | A CSV of 123,849 postings and a ZIP of 2,484 PDFs |
| [ResumeParsing annotations](https://github.com/paulgreaney/ResumeParsing) | Check whether the annotations could support a parser evaluation | 179 annotation files |

For the local CSV, seven rows lacked required fields. No IDs repeated. After normalizing titles and descriptions, we removed 13,231 duplicate postings, leaving **110,611 distinct postings**. We sampled from sorted IDs with seed 42. The PDF loader tried 101 files to get 100 usable resumes. One failed parsing or evidence checks.

None of the annotation filenames matched the resume IDs directly. Only five annotations matched the normalized text in the CSV inside the ZIP. That limited overlap and the lack of verified page transcripts left us without a reliable way to measure PDF transcription accuracy.

## Experiment 1 · Can the methods reproduce a reviewer’s order?

In [their 2023 study](https://doi.org/10.3390/info14080468), Natalia Vanetik and Genady Kogan asked which of five vacancies suit each CV. This reverses the question in the app. One person may match several jobs well while facing a very different pool of applicants for each one. **We have no human estimate of how accurately this app orders applicants for a vacancy.**

We parsed all 30 CVs and scored all 150 pairs with each method. TF-IDF compares weighted word counts. BM25 rewards matching terms while limiting the benefit of repetition and accounting for document length. Both built their statistics on the five jobs. The ATS used the same weighted score as the app.

The first reviewer repeated a vacancy and omitted another in two lists. We excluded just those lists. That left 28 rankings from the first reviewer and 30 from the second. The paired comparison uses the 28 CVs with both rankings. Replaying the run reproduced every pair score for each method.

**NDCG@5** gives extra weight to the first positions. A value of 1 means the order matches the reviewer’s exactly. **Spearman’s correlation** measures agreement across the whole list, from −1 for reverse order to +1 for identical order. The individual columns use all valid lists from each reviewer. The paired columns give the two reviewers equal weight on each shared CV.

| Method | Reviewer 1 NDCG@5 | Reviewer 2 NDCG@5 | Paired NDCG@5 | Paired Spearman |
| --- | ---: | ---: | ---: | ---: |
| TF-IDF | 0.886 | 0.813 | 0.848 | 0.212 |
| BM25 | 0.890 | 0.821 | **0.854** | **0.236** |
| Weighted ATS | 0.751 | 0.737 | 0.747 | −0.207 |

BM25 came closer to the reviewers on 23 CVs by mean NDCG@5. The ATS came closer on four. One tied. The reviewers themselves agreed on the first choice for only five of the 28 CVs. Their mean Spearman correlation was 0.171.

We resampled whole CVs 2,000 times, keeping the two opinions together. For ATS minus BM25, the mean NDCG@5 difference was −0.107 with a 95% bootstrap interval of [−0.146, −0.069]. The mean Spearman difference was −0.443 [−0.614, −0.289]. These intervals hold the five jobs fixed. They tell us little about a new set of roles.

### Where the methods disagreed most

On seven CVs, both reviewers placed the ATS’s first choice last. That happened zero times for BM25. Here are the three largest losses by mean NDCG@5. A position of 1 means the reviewer preferred that vacancy.

| Case | Highest ATS score | Reviewers’ ranks for the ATS pick | Reviewers’ ranks for the BM25 pick | ATS minus BM25 |
| --- | ---: | ---: | ---: | ---: |
| A | 42.22 | 5 and 5 | 2 and 1 | −0.348 |
| B | 53.31 | 5 and 5 | 1 and 2 | −0.258 |
| C | 60.98 | 4 and 5 | 1 and 2 | −0.242 |

The first case shows why the numerical lead alone is insufficient. The ATS gave its first choice 42.22 points, yet both reviewers put the job last. We did not isolate the contribution of skill detection and similarity in these errors. A follow-up should evaluate each component separately on new vacancies.

## Experiment 2 · Can two cutoffs predict fit labels?

We chose cutoffs to maximize macro F1 on the 60 calibration examples. F1 balances precision and recall. Macro F1 gives each label equal weight, even if one occurs much more often. The best cutoffs placed scores below 25.03 in “No Fit,” scores from 25.03 up to but excluding 25.54 in “Potential Fit” and scores of 25.54 or above in “Good Fit.”

We applied those cutoffs once to the 100 sampled test pairs. Each row below is a source label. Read across to see where those examples went.

| Source label | Predicted No Fit | Predicted Potential Fit | Predicted Good Fit | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| No Fit | 13 | 4 | 34 | 25.5% | 0.371 |
| Potential Fit | 2 | 2 | 17 | 9.5% | 0.133 |
| Good Fit | 4 | 3 | 21 | 75.0% | 0.420 |

The ATS achieved macro F1 of **0.308**. Always predicting the most frequent training label, “No Fit,” gave **0.225**. The ATS correctly labeled only 36 of 100 pairs, compared with 51 for the majority rule. The two metrics reward different behavior. The majority rule gets every “No Fit” right and misses both other classes entirely.

The “Potential Fit” interval was just 0.51 points wide. It caught two of 21 examples. Across the full splits, 476 distinct normalized resumes appeared in both training and test. We found no shared job descriptions or exact pairs. The source also leaves the label authorship unclear. We kept the thresholds out of the app.

## Experiment 3 · How long does search take?

We measured one client on an Apple M2 Pro with one warm-up per method and two passes over each sample. Each query asked for ten jobs. The median, or p50, describes a typical query. At p95, 95% of observed queries finished within the indicated time. The timer excludes PDF preparation and index construction. Every timed pass returned the same ten job IDs for the same method and query.

### 100 resumes against 10,000 jobs

Building the shared word index took 3.994 seconds. It occupied 70.98 MiB when serialized. Peak memory for the Python process, including preparation, was 1,085.8 MiB. The measurements exclude child processes.

| Method | Timed queries | Median | p95 | Queries per second |
| --- | ---: | ---: | ---: | ---: |
| TF-IDF | 200 | 4.59 ms | 5.90 ms | 222.77 |
| BM25 | 200 | 4.34 ms | 5.87 ms | 231.01 |

The sample represents one million possible pairs. We timed indexed word retrieval here. **The number of timed ATS calls in this run was zero.** The timings say how quickly we could retrieve a shortlist. Without judgments for these pairs, we cannot tell how many relevant jobs the shortlist missed.

### 10 resumes against 120 jobs

We reduced the sample to measure model inference. Preparing job vectors and the in-memory Qdrant index took 61 seconds. Each query includes starting Node and encoding the resume. Peak Python process memory reached 958.2 MiB.

| Method | Timed queries | Median | p95 | Queries per second |
| --- | ---: | ---: | ---: | ---: |
| TF-IDF | 20 | 1.00 ms | 1.90 ms | 945.58 |
| BM25 | 20 | 0.93 ms | 1.70 ms | 1,024.91 |
| Dense vector search | 20 | 960.89 ms | 1,867.10 ms | 0.94 |
| Hybrid search | 20 | 991.46 ms | 1,909.80 ms | 0.92 |
| Hybrid followed by ATS | 20 | 1,637.19 ms | 3,202.90 ms | 0.59 |

The [hybrid benchmark](../evals/ats/dense.py) combined the first 100 results from each of TF-IDF, BM25 and vector search. Each method contributed `1 / (60 + rank)` per returned job. We rescored the first 50 combined results with the ATS. Across two passes that meant 1,000 timed pair calls, plus 50 during warm-up.

This experiment reused precomputed job vectors and encoded the resume evidence for each query. The live app uses a different execution path. The pilot had only 20 timings per method, so the slowest observations have a large effect on p95. We left full-corpus dense indexing and the optional cross-encoder for future work.

### One job against 100 resumes in the app

We replayed the selected IDs, passed one job and 100 parsed resumes through the actual report builder in the [replay script](../evals/ats/verify.py) and opened every row. The check confirmed that each detail showed the same keyword count as the ranking.

| Backend operation | Time |
| --- | ---: |
| Prepare 100 PDFs, including archive checks | 8.35 s |
| Build the ranking and open the first detail | 54.70 s |
| Open a detail from the ranking | 4.44 ms median, 7.51 ms p95 |

The replay excludes browser transfer and rendering. We measured ranking, model inference and the first explanation together. We have no before-and-after timing for this exact workload, so these figures establish a baseline.

## What to test next

1. **Measure the task people use.** Sample new jobs. Ask independent reviewers to rank the same anonymized resumes for each job in randomized order. Compare BM25, skill coverage alone, similarity alone and the current blend. Reserve separate jobs for the final comparison before tuning any weights.
2. **Time the second job.** A completed report stays in session memory. A new job still encodes the same resumes again. Try caching the resume vectors for that session, clearing them with the documents. Compare first-job and second-job times, peak memory, every score and the final order.
3. **Measure startup separately.** Compare the current Node process per batch with a warm encoder using identical text windows. Check timeouts and score parity before changing the default.

## Reproduce this report

Start with the [research setup](../evals/ats/README.md#setup-and-first-run). You can reproduce the word-based baselines without the model or the two large local files. The full [run manifest](results/manifest.json) records the source revisions, input checksums, seed and model. The [aggregate results](results/metrics.json) include the unrounded metrics.

We ran the scoring code from `30f58f88ab` with the app and evaluation changes in the working tree, Python 3.15.3, Node.js 26.15.1 and seed 42. The model was `BAAI/bge-base-en` at revision `c6080e5aaeee3b64f52aa336e414e74d168ff5a9`. Use the checkout containing [the evaluation scripts](../evals/ats), since the base commit alone predates them.

The screenshots use bundled samples and invented text. The reference summaries omit applicant text, individual query files and private input paths. Keep the downloaded corpora and per-query cache local.
