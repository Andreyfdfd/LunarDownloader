using System;
using System.Collections.Generic;
using System.Net.Http;
using System.Runtime.Serialization;
using System.Runtime.Serialization.Json;
using System.Threading;
using System.Threading.Tasks;

namespace DownloaderPlus.Services
{
    internal sealed class YouTubeSearch
    {
        private static readonly HttpClient Client = new HttpClient { Timeout = TimeSpan.FromSeconds(25) };

        [DataContract]
        internal sealed class Result
        {
            [DataMember(Name = "id")] public VideoId Id { get; set; }
            [DataMember(Name = "snippet")] public Snippet Info { get; set; }
            public string Title => System.Net.WebUtility.HtmlDecode(Info?.Title ?? "");
            public string Channel => System.Net.WebUtility.HtmlDecode(Info?.Channel ?? "");
            public string Url => "https://www.youtube.com/watch?v=" + Id?.Value;
        }
        [DataContract]
        internal sealed class VideoId
        {
            [DataMember(Name = "videoId")] public string Value { get; set; }
        }
        [DataContract]
        internal sealed class Snippet
        {
            [DataMember(Name = "title")] public string Title { get; set; }
            [DataMember(Name = "channelTitle")] public string Channel { get; set; }
        }
        [DataContract]
        private sealed class Response
        {
            [DataMember(Name = "items")] public List<Result> Items { get; set; }
        }

        public async Task<List<Result>> SearchAsync(string query, string apiKey, CancellationToken cancellation)
        {
            if (string.IsNullOrWhiteSpace(query) || query.Length > 300)
                throw new ArgumentException("Введите поисковый запрос длиной до 300 символов.");
            if (string.IsNullOrWhiteSpace(apiKey))
                throw new ArgumentException("Укажите ключ YouTube Data API.");
            var url = "https://www.googleapis.com/youtube/v3/search?part=snippet&type=video&maxResults=20&q="
                + Uri.EscapeDataString(query.Trim()) + "&key=" + Uri.EscapeDataString(apiKey.Trim());
            using (var response = await Client.GetAsync(url, cancellation).ConfigureAwait(false))
            {
                if (!response.IsSuccessStatusCode)
                    throw new InvalidOperationException("YouTube API: HTTP " + (int)response.StatusCode);
                using (var stream = await response.Content.ReadAsStreamAsync().ConfigureAwait(false))
                {
                    cancellation.ThrowIfCancellationRequested();
                    var data = (Response)new DataContractJsonSerializer(typeof(Response)).ReadObject(stream);
                    var items = data?.Items ?? new List<Result>();
                    items.RemoveAll(item => item == null || !System.Text.RegularExpressions.Regex.IsMatch(item.Id?.Value ?? "", @"\A[A-Za-z0-9_-]{11}\z"));
                    return items;
                }
            }
        }
    }
}
