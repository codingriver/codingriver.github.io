        [Serializable]
        private sealed class ShopSummaryRequest
        {
            public string prefix;
            public int maxNodes;
        }

        [Serializable]
        private sealed class ShopSummaryMessage
        {
            public ShopSummaryRequest payload;
        }

        [Serializable]
        private sealed class ShopSummaryResult
        {
            public int visited;
            public int matching;
            public bool coverageComplete;
            public string truncationReason = "";
        }

        private async Task HandleLessonShopSummaryAsync(string id, string json, CancellationToken token)
        {
            const string route = "lesson.shopSummary";
            var request = JsonUtility.FromJson<ShopSummaryMessage>(json)?.payload;
            if (request == null || string.IsNullOrWhiteSpace(request.prefix)
                || request.prefix.Length > 48 || request.maxNodes < 1 || request.maxNodes > 5000)
            {
                await _bridge.SendErrorAsync(id, "LESSON_SHOP_ARGUMENT", "Provide a prefix and 1–5000 nodes.", token, route);
                return;
            }

            var completion = new TaskCompletionSource<ShopSummaryResult>(TaskCreationOptions.RunContinuationsAsynchronously);
            try
            {
                using (token.Register(() => completion.TrySetCanceled()))
                {
                    _bridge.EnqueueTracked(id, () =>
                    {
                        if (token.IsCancellationRequested) return;
                        try { completion.TrySetResult(ScanLessonShop(request)); }
                        catch (Exception error) { completion.TrySetException(error); }
                    }, code => completion.TrySetException(new InvalidOperationException(code)));
                    await _bridge.SendResultAsync(id, route, await completion.Task, token);
                }
            }
            catch (OperationCanceledException) { throw; }
            catch (Exception error)
            {
                await _bridge.SendErrorAsync(id, "LESSON_SHOP_SUMMARY_FAILED", error.Message, token, route,
                    errorDetail: null, exception: error);
            }
        }

        private static ShopSummaryResult ScanLessonShop(ShopSummaryRequest request)
        {
            var result = new ShopSummaryResult();
            var roots = new List<GameObject>();
            var parents = new Stack<(Transform node, int nextChild)>();
            for (int sceneIndex = 0; sceneIndex < SceneManager.sceneCount; sceneIndex++)
            {
                var scene = SceneManager.GetSceneAt(sceneIndex);
                if (!scene.isLoaded) continue;
                roots.Clear();
                scene.GetRootGameObjects(roots);
                foreach (var root in roots)
                {
                    parents.Push((root.transform, -1));
                    while (parents.Count != 0)
                    {
                        var (node, nextChild) = parents.Pop();
                        if (nextChild < 0)
                        {
                            if (result.visited == request.maxNodes)
                            {
                                result.truncationReason = "node_budget";
                                return result;
                            }
                            if (node.name.StartsWith(request.prefix, StringComparison.Ordinal))
                                result.matching++;
                            result.visited++;
                            nextChild = 0;
                        }
                        if (nextChild < node.childCount)
                        {
                            parents.Push((node, nextChild + 1));
                            parents.Push((node.GetChild(nextChild), -1));
                        }
                    }
                }
            }
            result.coverageComplete = true;
            return result;
        }
