# Offline shortlist check (no model calls)

needed = own-domain tools a successful run called; cover = all of them in the shortlist; recall = share of them in it.


### Leave-one-task-out on train (used to choose m, prior, k; kNN excludes the task's own runs, FOLLOWED_BY counts and the domain prior still include them) (n = 149 successful runs)

| k | method | recall | cover | domain_ok | cover_airline | cover_retail |
|---|---|---|---|---|---|---|
| 5 | text | 28% | 0% | 97% | 0% | 0% |
| 5 | popular | 80% | 32% | 100% | 59% | 9% |
| 5 | graph(m=3, prior=0.0) | 78% | 34% | 100% | 65% | 7% |
| 5 | graph(m=5, prior=0.0) | 80% | 38% | 100% | 68% | 12% |
| 5 | graph(m=10, prior=0.0) | 82% | 39% | 100% | 68% | 15% |
| 5 | graph(m=3, prior=0.5) | 80% | 34% | 100% | 66% | 6% |
| 5 | graph(m=3, prior=1.0) | 80% | 32% | 100% | 65% | 5% |
| 5 | graph(m=5, prior=0.5) | 81% | 35% | 100% | 68% | 7% |
| 5 | graph(m=5, prior=1.0) | 80% | 32% | 100% | 66% | 4% |
| 5 | graph(m=10, prior=0.5) | 81% | 36% | 100% | 69% | 7% |
| 5 | graph(m=10, prior=1.0) | 82% | 36% | 100% | 69% | 9% |
| 5 | hybrid(m=3, prior=0.5, j=2) | 69% | 23% | 100% | 50% | 0% |
| 5 | hybrid(m=3, prior=0.5, j=3) | 49% | 0% | 100% | 0% | 0% |
| 5 | hybrid(m=5, prior=0.5, j=2) | 69% | 23% | 100% | 50% | 0% |
| 5 | hybrid(m=5, prior=0.5, j=3) | 49% | 0% | 100% | 0% | 0% |
| 5 | hybrid(m=10, prior=0.5, j=2) | 70% | 24% | 100% | 52% | 0% |
| 5 | hybrid(m=10, prior=0.5, j=3) | 49% | 0% | 100% | 0% | 0% |
| 6 | text | 32% | 0% | 97% | 0% | 0% |
| 6 | popular | 85% | 46% | 100% | 74% | 22% |
| 6 | graph(m=3, prior=0.0) | 85% | 45% | 100% | 71% | 24% |
| 6 | graph(m=5, prior=0.0) | 85% | 47% | 100% | 72% | 26% |
| 6 | graph(m=10, prior=0.0) | 87% | 52% | 100% | 75% | 32% |
| 6 | graph(m=3, prior=0.5) | 85% | 44% | 100% | 68% | 25% |
| 6 | graph(m=3, prior=1.0) | 87% | 50% | 100% | 68% | 35% |
| 6 | graph(m=5, prior=0.5) | 87% | 51% | 100% | 68% | 37% |
| 6 | graph(m=5, prior=1.0) | 88% | 54% | 100% | 74% | 38% |
| 6 | graph(m=10, prior=0.5) | 87% | 52% | 100% | 72% | 36% |
| 6 | graph(m=10, prior=1.0) | 86% | 50% | 100% | 72% | 31% |
| 6 | hybrid(m=3, prior=0.5, j=2) | 79% | 30% | 100% | 60% | 5% |
| 6 | hybrid(m=3, prior=0.5, j=3) | 71% | 24% | 100% | 52% | 0% |
| 6 | hybrid(m=5, prior=0.5, j=2) | 79% | 32% | 100% | 62% | 6% |
| 6 | hybrid(m=5, prior=0.5, j=3) | 71% | 24% | 100% | 53% | 0% |
| 6 | hybrid(m=10, prior=0.5, j=2) | 80% | 35% | 100% | 62% | 12% |
| 6 | hybrid(m=10, prior=0.5, j=3) | 72% | 25% | 100% | 54% | 0% |
| 8 | text | 39% | 1% | 97% | 3% | 0% |
| 8 | popular | 92% | 69% | 100% | 87% | 54% |
| 8 | graph(m=3, prior=0.0) | 93% | 66% | 100% | 79% | 56% |
| 8 | graph(m=5, prior=0.0) | 93% | 66% | 100% | 74% | 59% |
| 8 | graph(m=10, prior=0.0) | 94% | 70% | 100% | 82% | 60% |
| 8 | graph(m=3, prior=0.5) | 93% | 68% | 100% | 81% | 57% |
| 8 | graph(m=3, prior=1.0) | 94% | 70% | 100% | 82% | 59% |
| 8 | graph(m=5, prior=0.5) | 94% | 70% | 100% | 82% | 59% |
| 8 | graph(m=5, prior=1.0) | 94% | 72% | 100% | 82% | 64% |
| 8 | graph(m=10, prior=0.5) | 94% | 72% | 100% | 82% | 63% |
| 8 | graph(m=10, prior=1.0) | 93% | 70% | 100% | 81% | 62% |
| 8 | hybrid(m=3, prior=0.5, j=2) | 90% | 58% | 100% | 72% | 46% |
| 8 | hybrid(m=3, prior=0.5, j=3) | 89% | 55% | 100% | 74% | 40% |
| 8 | hybrid(m=5, prior=0.5, j=2) | 91% | 62% | 100% | 72% | 53% |
| 8 | hybrid(m=5, prior=0.5, j=3) | 90% | 56% | 100% | 74% | 42% |
| 8 | hybrid(m=10, prior=0.5, j=2) | 91% | 64% | 100% | 75% | 56% |
| 8 | hybrid(m=10, prior=0.5, j=3) | 90% | 59% | 100% | 75% | 46% |
| 10 | text | 50% | 4% | 97% | 9% | 0% |
| 10 | popular | 97% | 82% | 100% | 94% | 72% |
| 10 | graph(m=3, prior=0.0) | 96% | 81% | 100% | 93% | 72% |
| 10 | graph(m=5, prior=0.0) | 97% | 85% | 100% | 93% | 79% |
| 10 | graph(m=10, prior=0.0) | 96% | 81% | 100% | 94% | 70% |
| 10 | graph(m=3, prior=0.5) | 96% | 82% | 100% | 93% | 73% |
| 10 | graph(m=3, prior=1.0) | 97% | 87% | 100% | 93% | 83% |
| 10 | graph(m=5, prior=0.5) | 97% | 87% | 100% | 93% | 82% |
| 10 | graph(m=5, prior=1.0) | 97% | 86% | 100% | 93% | 80% |
| 10 | graph(m=10, prior=0.5) | 97% | 85% | 100% | 94% | 76% |
| 10 | graph(m=10, prior=1.0) | 97% | 86% | 100% | 96% | 78% |
| 10 | hybrid(m=3, prior=0.5, j=2) | 96% | 80% | 100% | 82% | 78% |
| 10 | hybrid(m=3, prior=0.5, j=3) | 96% | 80% | 100% | 84% | 76% |
| 10 | hybrid(m=5, prior=0.5, j=2) | 96% | 80% | 100% | 84% | 78% |
| 10 | hybrid(m=5, prior=0.5, j=3) | 96% | 83% | 100% | 85% | 80% |
| 10 | hybrid(m=10, prior=0.5, j=2) | 95% | 76% | 100% | 85% | 69% |
| 10 | hybrid(m=10, prior=0.5, j=3) | 95% | 78% | 100% | 85% | 72% |

### Held-out (graph built from train only; ground truth = held-out A/B successful runs) (n = 125 successful runs)

| k | method | recall | cover | domain_ok | cover_airline | cover_retail |
|---|---|---|---|---|---|---|
| 5 | text | 31% | 0% | 94% | 0% | 0% |
| 5 | popular | 72% | 24% | 98% | 42% | 11% |
| 5 | graph(m=5, prior=0.0) | 73% | 22% | 98% | 36% | 11% |
| 5 | graph(m=5, prior=0.5) | 74% | 22% | 98% | 36% | 11% |
| 5 | graph(m=5, prior=1.0) | 74% | 22% | 98% | 36% | 11% |
| 5 | hybrid(m=5, prior=0.5, j=2) | 64% | 14% | 98% | 33% | 0% |
| 5 | hybrid(m=5, prior=0.5, j=3) | 48% | 0% | 98% | 0% | 0% |
| 6 | text | 34% | 0% | 93% | 0% | 0% |
| 6 | popular | 75% | 28% | 98% | 42% | 18% |
| 6 | graph(m=5, prior=0.0) | 78% | 30% | 98% | 40% | 22% |
| 6 | graph(m=5, prior=0.5) | 78% | 30% | 98% | 40% | 22% |
| 6 | graph(m=5, prior=1.0) | 79% | 32% | 98% | 46% | 22% |
| 6 | hybrid(m=5, prior=0.5, j=2) | 77% | 24% | 98% | 46% | 8% |
| 6 | hybrid(m=5, prior=0.5, j=3) | 67% | 14% | 98% | 35% | 0% |
| 8 | text | 40% | 2% | 95% | 4% | 0% |
| 8 | popular | 79% | 34% | 98% | 42% | 29% |
| 8 | graph(m=5, prior=0.0) | 86% | 47% | 98% | 48% | 47% |
| 8 | graph(m=5, prior=0.5) | 86% | 46% | 98% | 46% | 47% |
| 8 | graph(m=5, prior=1.0) | 85% | 45% | 98% | 46% | 44% |
| 8 | hybrid(m=5, prior=0.5, j=2) | 88% | 59% | 98% | 62% | 57% |
| 8 | hybrid(m=5, prior=0.5, j=3) | 90% | 63% | 98% | 65% | 62% |
| 10 | text | 49% | 4% | 96% | 10% | 0% |
| 10 | popular | 91% | 65% | 98% | 71% | 60% |
| 10 | graph(m=5, prior=0.0) | 89% | 55% | 98% | 56% | 55% |
| 10 | graph(m=5, prior=0.5) | 90% | 58% | 98% | 60% | 56% |
| 10 | graph(m=5, prior=1.0) | 92% | 66% | 98% | 65% | 66% |
| 10 | hybrid(m=5, prior=0.5, j=2) | 92% | 70% | 98% | 67% | 73% |
| 10 | hybrid(m=5, prior=0.5, j=3) | 93% | 75% | 98% | 75% | 75% |
