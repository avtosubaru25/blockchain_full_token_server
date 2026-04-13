// 📢 Telegram: @alligatorCCCP
// ☕ Donation (TON): UQA7lZoftylpJmdMt_FQp9g6Go-DV1Fsn64nyxy8yojHLMDn
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Runtime.Serialization;
using System.Windows;
using System.Windows.Media;
using System.Net.Http;
using System.Threading.Tasks;
using Newtonsoft.Json;
using TigerTrade.Chart.Base;
using TigerTrade.Chart.Base.Enums;
using TigerTrade.Chart.Indicators.Common;
using TigerTrade.Chart.Indicators.Enums;
using TigerTrade.Core.UI.Converters;
using TigerTrade.Core.Utils.Time;
using TigerTrade.Dx;
using TigerTrade.Dx.Enums;
using System.Linq;
using System.Threading;

namespace TigerTrade.Chart.Indicators.Custom
{
    [TypeConverter(typeof(EnumDescriptionTypeConverter))]
    [DataContract(Name = "TokenDataDisplayType", Namespace = "http://schemas.datacontract.org/2004/07/TigerTrade.Chart.Indicators.Custom")]
    public enum TokenDataDisplayType
    {
        [EnumMember(Value = "TotalTransactions"), Description("Общее кол-во транзакций")]
        TotalTransactions,
        [EnumMember(Value = "TotalVolumeUSD"), Description("Общий объём USD")]
        TotalVolumeUSD,
        [EnumMember(Value = "TotalGasUsed"), Description("Общий газ")]
        TotalGasUsed,
        [EnumMember(Value = "SmartActiveTokens"), Description("Смарт-активные токены")]
        SmartActiveTokens,
        [EnumMember(Value = "SpeedActiveTokens"), Description("Скорость-активные токены")]
        SpeedActiveTokens,
        [EnumMember(Value = "AllActiveTokens"), Description("Все активные токены")]
        AllActiveTokens,
        [EnumMember(Value = "UniqueTokens"), Description("Уникальные токены")]
        UniqueTokens,
        [EnumMember(Value = "WhaleTransactions"), Description("Whale транзакции")]
        WhaleTransactions,
        [EnumMember(Value = "AverageTransactionValue"), Description("Средняя стоимость TX")]
        AverageTransactionValue,
        [EnumMember(Value = "TransactionSpeed"), Description("Скорость транзакций")]
        TransactionSpeed
    }

    // Модели данных для Token Analytics API
    public class TokenAnalyticsData
    {
        public string timestamp { get; set; }
        public int total_transactions { get; set; }
        public double total_volume_usd { get; set; }
        public int total_gas_used { get; set; }
        public List<string> smart_active_tokens { get; set; }
        public List<string> speed_active_tokens { get; set; }
        public List<string> all_active_tokens { get; set; }
        public ActivityBreakdown activity_breakdown { get; set; }
        public Dictionary<string, TokenData> token_data { get; set; }
    }

    public class ActivityBreakdown
    {
        public int only_smart_count { get; set; }
        public int only_speed_count { get; set; }
        public int both_types_count { get; set; }
        public int total_active_count { get; set; }
    }

    public class TokenData
    {
        public string symbol { get; set; }               // Добавлено: символ токена
        public string token_address { get; set; }        // Добавлено: адрес токена
        public int transactions { get; set; }            // Исправлено: было "transactions"
        public double volume_tokens { get; set; }
        public double volume_usd { get; set; }
        public int total_gas_used { get; set; }
        public int unique_senders { get; set; }          // Оставлено для совместимости (может быть 0)
        public int unique_receivers { get; set; }        // Оставлено для совместимости (может быть 0)
        public int whale_count { get; set; }
        public int error_count { get; set; }             // Добавлено: количество ошибочных записей
        public double error_rate { get; set; }           // Добавлено: процент ошибок
    }

    public class TokenHistoryItem
    {
        public string timestamp { get; set; }
        public int total_transactions { get; set; }
        public double total_volume_usd { get; set; }
        public int total_gas_used { get; set; }
        public List<string> smart_active_tokens { get; set; }
        public List<string> speed_active_tokens { get; set; }
        public List<string> all_active_tokens { get; set; }
        public ActivityBreakdown activity_breakdown { get; set; }
        public Dictionary<string, TokenData> token_data { get; set; }
    }

    public class TokenHistoryData
    {
        public List<TokenHistoryItem> history { get; set; }
        public int count { get; set; }
        public int requested_intervals { get; set; }
    }

    public class TokenAPIResponse
    {
        public bool success { get; set; }
        public TokenAnalyticsData data { get; set; }
        public string error { get; set; }
        public string timestamp { get; set; }
        public double execution_time_ms { get; set; }
    }

    public class TokenHistoryResponse
    {
        public bool success { get; set; }
        public TokenHistoryData data { get; set; }
        public string error { get; set; }
        public string timestamp { get; set; }
        public double execution_time_ms { get; set; }
    }

    // Упрощенный класс для хранения данных токенов
    public class TokenDataItem
    {
        public DateTime Time { get; set; }
        public double Value { get; set; }
        public bool IsAlert { get; set; }
    }

    [DataContract(Name = "TokenAnalyticsIndicator", Namespace = "http://schemas.datacontract.org/2004/07/TigerTrade.Chart.Indicators.Custom")]
    [Indicator("X_TokenAnalytics", "*Token Analytics", true, Type = typeof(TokenAnalyticsIndicator))]
    internal sealed class TokenAnalyticsIndicator : IndicatorBase
    {
        private HttpClient _httpClient;
        private System.Threading.Timer _updateTimer;
        private volatile bool _isLoading = false;

        private TokenDataDisplayType _primaryData;
        private int _historyDepth;
        private int _timeZoneOffset;
        private string _serverUrl;
        private XColor _upColor;
        private XBrush _upBrush;
        private XPen _upPen;
        private XColor _downColor;
        private XBrush _downBrush;
        private XPen _downPen;
        private XColor _realtimeColor;
        private XBrush _realtimeBrush;
        private XPen _realtimePen;

        // Настройки алертов
        private XColor _alertColor;
        private XBrush _alertBrush;
        private XPen _alertPen;
        private double _alertThreshold;
        private bool _enableAlerts;

        // Настройки треугольников
        private bool _showTriangles;
        private double _triangleBaseSize;
        private double _triangleOffset;
        private XColor _triangleColor;
        private XBrush _triangleBrush;
        private XPen _trianglePen;

        // Простое хранилище данных
        private volatile List<TokenDataItem> _tokenData = new List<TokenDataItem>();
        private List<TokenHistoryItem> _rawHistoryData = null; // Кеш сырых данных от API
        private int _lastProcessedCandleCount = 0;

        #region Настройки индикатора

        [DataMember(Name = "ServerUrl"), DefaultValue("http://localhost:8001")]
        [Category("Подключение"), DisplayName("URL Token Analytics API")]
        [Description("URL вашего Token Analytics сервера")]
        public string ServerUrl
        {
            get => _serverUrl ?? "http://localhost:8001";
            set
            {
                if (value == _serverUrl) return;
                _serverUrl = value;
                // ServerUrl изменился - нужен новый запрос к API
                LoadDataAsync();
                OnPropertyChanged();
            }
        }

        [DataMember(Name = "PrimaryData"), DefaultValue(TokenDataDisplayType.TotalVolumeUSD)]
        [Category("Параметры"), DisplayName("Основные данные")]
        [Description("Выберите метрику для отображения в гистограмме")]
        public TokenDataDisplayType PrimaryData
        {
            get => _primaryData;
            set
            {
                if (value == _primaryData) return;
                _primaryData = value;
                // PrimaryData изменилась - пересчитываем только визуализацию
                RecalculateVisualization();
                OnPropertyChanged();
            }
        }

        [DataMember(Name = "HistoryDepth"), DefaultValue(50)]
        [Category("Параметры"), DisplayName("Глубина истории")]
        [Description("Количество интервалов для исторических данных")]
        public int HistoryDepth
        {
            get => _historyDepth;
            set
            {
                if (value == _historyDepth) return;
                _historyDepth = value;
                // HistoryDepth изменилась - нужен новый запрос к API
                LoadDataAsync();
                OnPropertyChanged();
            }
        }

        [DataMember(Name = "TimeZoneOffset"), DefaultValue(5)]
        [Category("Подключение"), DisplayName("Часовой пояс сервера")]
        [Description("Часовой пояс Python сервера (UTC+5 = 5, UTC+3 = 3, UTC+0 = 0)")]
        public int TimeZoneOffset
        {
            get => _timeZoneOffset;
            set
            {
                if (value == _timeZoneOffset) return;
                _timeZoneOffset = value;
                // TimeZone изменился - пересчитываем только визуализацию
                RecalculateVisualization();
                OnPropertyChanged();
            }
        }

        [DataMember(Name = "AlertThreshold"), DefaultValue(1000.0)]
        [Category("Алерты"), DisplayName("Пороговое значение")]
        [Description("Значение для срабатывания алерта и смены цвета")]
        public double AlertThreshold
        {
            get => _alertThreshold;
            set
            {
                if (Math.Abs(value - _alertThreshold) < 0.01) return;
                _alertThreshold = value;
                // AlertThreshold изменился - пересчитываем только визуализацию
                RecalculateVisualization();
                OnPropertyChanged();
            }
        }

        [DataMember(Name = "EnableAlerts"), DefaultValue(true)]
        [Category("Алерты"), DisplayName("Включить алерты")]
        [Description("Показывать алерты при превышении порога")]
        public bool EnableAlerts
        {
            get => _enableAlerts;
            set
            {
                if (value == _enableAlerts) return;
                _enableAlerts = value;
                OnPropertyChanged();
            }
        }

        [DataMember(Name = "ShowTriangles"), DefaultValue(true)]
        [Category("Алерты"), DisplayName("Показывать треугольники")]
        [Description("Отображать треугольники при превышении порога")]
        public bool ShowTriangles
        {
            get => _showTriangles;
            set
            {
                if (value == _showTriangles) return;
                _showTriangles = value;
                OnPropertyChanged();
            }
        }

        [DataMember(Name = "TriangleBaseSize"), DefaultValue(8.0)]
        [Category("Алерты"), DisplayName("Размер треугольника")]
        [Description("Размер треугольника в пикселях")]
        public double TriangleBaseSize
        {
            get => _triangleBaseSize;
            set
            {
                value = Math.Max(3.0, Math.Min(30.0, value));
                if (Math.Abs(value - _triangleBaseSize) < 0.01) return;
                _triangleBaseSize = value;
                OnPropertyChanged();
            }
        }

        [DataMember(Name = "TriangleOffset"), DefaultValue(15.0)]
        [Category("Алерты"), DisplayName("Отступ треугольника")]
        [Description("Расстояние от значения до треугольника")]
        public double TriangleOffset
        {
            get => _triangleOffset;
            set
            {
                value = Math.Max(5.0, Math.Min(50.0, value));
                if (Math.Abs(value - _triangleOffset) < 0.01) return;
                _triangleOffset = value;
                OnPropertyChanged();
            }
        }

        [DataMember(Name = "UpColor"), DefaultValue(typeof(XColor), "Green")]
        [Category("Стиль"), DisplayName("Цвет роста")]
        public XColor UpColor
        {
            get => _upColor;
            set
            {
                if (value == _upColor) return;
                _upColor = value;
                _upBrush = new XBrush(_upColor);
                _upPen = new XPen(_upBrush, 1);
                OnPropertyChanged();
            }
        }

        [DataMember(Name = "DownColor"), DefaultValue(typeof(XColor), "Red")]
        [Category("Стиль"), DisplayName("Цвет падения")]
        public XColor DownColor
        {
            get => _downColor;
            set
            {
                if (value == _downColor) return;
                _downColor = value;
                _downBrush = new XBrush(_downColor);
                _downPen = new XPen(_downBrush, 1);
                OnPropertyChanged();
            }
        }

        [DataMember(Name = "RealtimeColor"), DefaultValue(typeof(XColor), "White")]
        [Category("Стиль"), DisplayName("Цвет реал-тайм")]
        public XColor RealtimeColor
        {
            get => _realtimeColor;
            set
            {
                if (value == _realtimeColor) return;
                _realtimeColor = value;
                _realtimeBrush = new XBrush(_realtimeColor);
                _realtimePen = new XPen(_realtimeBrush, 1);
                OnPropertyChanged();
            }
        }

        [DataMember(Name = "AlertColor"), DefaultValue(typeof(XColor), "Orange")]
        [Category("Стиль"), DisplayName("Цвет алерта")]
        [Description("Цвет столбцов при превышении порогового значения")]
        public XColor AlertColor
        {
            get => _alertColor;
            set
            {
                if (value == _alertColor) return;
                _alertColor = value;
                _alertBrush = new XBrush(_alertColor);
                _alertPen = new XPen(_alertBrush, 1);
                OnPropertyChanged();
            }
        }

        [DataMember(Name = "TriangleColor"), DefaultValue(typeof(XColor), "Yellow")]
        [Category("Стиль"), DisplayName("Цвет треугольника")]
        [Description("Цвет треугольников индикатора")]
        public XColor TriangleColor
        {
            get => _triangleColor;
            set
            {
                if (value == _triangleColor) return;
                _triangleColor = value;
                _triangleBrush = new XBrush(_triangleColor);
                _trianglePen = new XPen(_triangleBrush, 2);
                OnPropertyChanged();
            }
        }

        #endregion

        [Browsable(false)]
        public override bool ShowIndicatorValues => true;

        [Browsable(false)]
        public override bool ShowIndicatorLabels => true;

        [Browsable(false)]
        public override IndicatorCalculation Calculation => IndicatorCalculation.OnBarClose;

        public TokenAnalyticsIndicator()
        {
            ShowIndicatorTitle = true;

            _httpClient = new HttpClient();
            _httpClient.Timeout = TimeSpan.FromSeconds(10);

            // Настройки по умолчанию
            ServerUrl = "http://localhost:8001";
            PrimaryData = TokenDataDisplayType.TotalVolumeUSD;
            HistoryDepth = 50;
            TimeZoneOffset = 5; // UTC+5 часовой пояс сервера
            UpColor = Colors.Green;
            DownColor = Colors.Red;
            RealtimeColor = Colors.White;
            AlertColor = Colors.Orange;
            AlertThreshold = 1000.0;
            EnableAlerts = true;
            ShowTriangles = true;
            TriangleBaseSize = 8.0;
            TriangleOffset = 15.0;
            TriangleColor = Colors.Yellow;

            InitializeBrushes();
            StartTimer();
        }

        [OnDeserialized]
        private void OnDeserialized(StreamingContext context)
        {
            if (_httpClient == null)
            {
                _httpClient = new HttpClient();
                _httpClient.Timeout = TimeSpan.FromSeconds(10);
            }
            InitializeBrushes();
            StartTimer();
        }

        private void InitializeBrushes()
        {
            _upBrush = new XBrush(UpColor);
            _upPen = new XPen(_upBrush, 1);
            _downBrush = new XBrush(DownColor);
            _downPen = new XPen(_downBrush, 1);
            _realtimeBrush = new XBrush(RealtimeColor);
            _realtimePen = new XPen(_realtimeBrush, 1);
            _alertBrush = new XBrush(AlertColor);
            _alertPen = new XPen(_alertBrush, 1);
            _triangleBrush = new XBrush(TriangleColor);
            _trianglePen = new XPen(_triangleBrush, 2);
        }

        public override string ToString()
        {
            var metricName = GetMetricDisplayName(PrimaryData);
            return $"Token {metricName}";
        }

        private string GetMetricDisplayName(TokenDataDisplayType dataType)
        {
            switch (dataType)
            {
                case TokenDataDisplayType.TotalTransactions:
                    return "TXs";
                case TokenDataDisplayType.TotalVolumeUSD:
                    return "Volume USD";
                case TokenDataDisplayType.TotalGasUsed:
                    return "Gas";
                case TokenDataDisplayType.SmartActiveTokens:
                    return "Smart Active";
                case TokenDataDisplayType.SpeedActiveTokens:
                    return "Speed Active";
                case TokenDataDisplayType.AllActiveTokens:
                    return "All Active";
                case TokenDataDisplayType.UniqueTokens:
                    return "Unique";
                case TokenDataDisplayType.WhaleTransactions:
                    return "Whales";
                case TokenDataDisplayType.AverageTransactionValue:
                    return "Avg Value";
                case TokenDataDisplayType.TransactionSpeed:
                    return "TX Speed";
                default:
                    return "Data";
            }
        }

        private void StartTimer()
        {
            if (_updateTimer == null)
            {
                _updateTimer = new System.Threading.Timer(
                    TimerCallback,
                    null,
                    TimeSpan.FromSeconds(10), // Увеличили задержку первого запуска
                    TimeSpan.FromSeconds(15)
                );

            }
        }

        private void TimerCallback(object state)
        {
            // Всегда пытаемся загрузить данные, независимо от DataProvider
            if (!_isLoading)
            {
                LoadDataAsync();
            }
            else
            {
            }
        }

        protected override void Execute()
        {

            if (ClearData)
            {
                Clear();
                _lastProcessedCandleCount = 0;
            }

            // Проверяем что DataProvider существует и имеет данные
            if (DataProvider == null || DataProvider.Count == 0)
            {
                return;
            }

            // Загружаем данные при первом запуске ИЛИ когда появились свечи
            if (!_isLoading && _lastProcessedCandleCount == 0)
            {
                LoadDataAsync();
            }

            // Обновляем при новой свече
            if (DataProvider.Count > _lastProcessedCandleCount)
            {
                var newCandle = DataProvider.GetRawCluster(DataProvider.Count - 1);
                if (newCandle != null)
                {
                    _lastProcessedCandleCount = DataProvider.Count;

                    // Обновляем данные при новой свече
                    if (!_isLoading)
                    {
                        LoadDataAsync();
                    }
                }
            }
        }

        private void Clear()
        {
            _tokenData = new List<TokenDataItem>();
            _lastProcessedCandleCount = 0;
        }

        private void RecalculateVisualization()
        {
            // Пересчитываем визуализацию без нового запроса к API
            if (_rawHistoryData != null && _rawHistoryData.Count > 0)
            {
                var task = ProcessHistoryData(_rawHistoryData);
                // Не ждем выполнения, чтобы не блокировать UI
            }
        }

        private async void LoadDataAsync()
        {
            if (_isLoading)
            {
                return;
            }
            _isLoading = true;

            try
            {

                if (_httpClient == null)
                {
                    _httpClient = new HttpClient();
                    _httpClient.Timeout = TimeSpan.FromSeconds(10);
                    }

                var url = $"{ServerUrl.TrimEnd('/')}/api/tokens/history?intervals={HistoryDepth}";
                System.Diagnostics.Debug.WriteLine($"[TOKEN API] Запрос: {url}");

                var cts = new CancellationTokenSource(TimeSpan.FromSeconds(12));
                var response = await _httpClient.GetAsync(url, cts.Token);

                System.Diagnostics.Debug.WriteLine($"[TOKEN API] Ответ: {response.StatusCode}");

                if (response.IsSuccessStatusCode)
                {
                    var responseContent = await response.Content.ReadAsStringAsync();

                    var apiResponse = JsonConvert.DeserializeObject<TokenHistoryResponse>(responseContent);

                    if (apiResponse?.success == true && apiResponse.data?.history != null)
                    {
                        _rawHistoryData = apiResponse.data.history; // Сохраняем в кеш
                        await ProcessHistoryData(apiResponse.data.history);
                    }
                    else
                    {
                    }
                }
                else
                {
                    var errorContent = await response.Content.ReadAsStringAsync();
                }
            }
            catch (Exception ex)
            {
            }
            finally
            {
                _isLoading = false;
            }
        }

        private async Task ProcessHistoryData(List<TokenHistoryItem> history)
        {
            if (DataProvider == null || DataProvider.Count == 0)
            {
                return;
            }
            if (history == null || history.Count == 0)
            {
                return;
            }


            if (history.Count > 0)
            {
                var first = DateTime.Parse(history[0].timestamp);
                var last = DateTime.Parse(history[history.Count - 1].timestamp);
            }

            // Получаем последнюю свечу для сравнения времени
            var lastCandle = DataProvider.GetRawCluster(DataProvider.Count - 1);
            if (lastCandle != null)
            {
            }

            // Конвертируем данные истории
            var tokenItems = new List<TokenDataItem>();

            foreach (var item in history)
            {
                var apiTime = DateTime.Parse(item.timestamp);
                // Конвертируем из местного времени сервера в UTC
                var correctedTime = apiTime.AddHours(-TimeZoneOffset);

                var value = GetHistoryDataValue(PrimaryData, item);
                var isAlert = value >= AlertThreshold;

                tokenItems.Add(new TokenDataItem
                {
                    Time = correctedTime, // Используем скорректированное время
                    Value = value,
                    IsAlert = isAlert
                });

                // Логируем первые 3 записи
                if (tokenItems.Count <= 3)
                {
                }
            }

            _tokenData = tokenItems;
        }

        private double GetHistoryDataValue(TokenDataDisplayType dataType, TokenHistoryItem data)
        {
            switch (dataType)
            {
                case TokenDataDisplayType.TotalTransactions:
                    return data.total_transactions;
                case TokenDataDisplayType.TotalVolumeUSD:
                    return data.total_volume_usd;
                case TokenDataDisplayType.TotalGasUsed:
                    return data.total_gas_used;
                case TokenDataDisplayType.SmartActiveTokens:
                    return data.smart_active_tokens?.Count ?? 0;
                case TokenDataDisplayType.SpeedActiveTokens:
                    return data.speed_active_tokens?.Count ?? 0;
                case TokenDataDisplayType.AllActiveTokens:
                    return data.all_active_tokens?.Count ?? 0;
                case TokenDataDisplayType.UniqueTokens:
                    return data.token_data?.Count ?? 0;
                case TokenDataDisplayType.WhaleTransactions:
                    return data.token_data?.Values.Sum(t => t.whale_count) ?? 0;
                case TokenDataDisplayType.AverageTransactionValue:
                    if (data.total_transactions > 0)
                        return data.total_volume_usd / data.total_transactions;
                    return 0;
                case TokenDataDisplayType.TransactionSpeed:
                    return data.total_transactions / 15.0; // транзакций в секунду
                default:
                    return data.total_transactions;
            }
        }

        private async Task ProcessCurrentData(TokenAnalyticsData currentData)
        {
            if (DataProvider == null || DataProvider.Count == 0)
            {
                return;
            }


            // Создаем одну запись с текущим временем
            var currentTime = DateTime.Now; // Используем текущее время
            var value = GetCurrentDataValue(PrimaryData, currentData);
            var isAlert = value >= AlertThreshold;


            // Создаем несколько записей для последних свечей (чтобы увидеть на графике)
            var tokenItems = new List<TokenDataItem>();

            // Добавляем текущее значение для последних 10 свечей
            for (int i = 0; i < 10; i++)
            {
                tokenItems.Add(new TokenDataItem
                {
                    Time = currentTime.AddMinutes(-i), // Разные времена для покрытия свечей
                    Value = value,
                    IsAlert = isAlert
                });
            }

            _tokenData = tokenItems;

        }

        private double GetCurrentDataValue(TokenDataDisplayType dataType, TokenAnalyticsData data)
        {
            switch (dataType)
            {
                case TokenDataDisplayType.TotalTransactions:
                    return data.total_transactions;
                case TokenDataDisplayType.TotalVolumeUSD:
                    return data.total_volume_usd;
                case TokenDataDisplayType.TotalGasUsed:
                    return data.total_gas_used;
                case TokenDataDisplayType.SmartActiveTokens:
                    return data.smart_active_tokens?.Count ?? 0;
                case TokenDataDisplayType.SpeedActiveTokens:
                    return data.speed_active_tokens?.Count ?? 0;
                case TokenDataDisplayType.AllActiveTokens:
                    return data.all_active_tokens?.Count ?? 0;
                case TokenDataDisplayType.UniqueTokens:
                    return data.token_data?.Count ?? 0;
                case TokenDataDisplayType.WhaleTransactions:
                    return data.token_data?.Values.Sum(t => t.whale_count) ?? 0;
                case TokenDataDisplayType.AverageTransactionValue:
                    if (data.total_transactions > 0)
                        return data.total_volume_usd / data.total_transactions;
                    return 0;
                case TokenDataDisplayType.TransactionSpeed:
                    return data.total_transactions / 15.0;
                default:
                    return data.total_transactions;
            }
        }


        private DateTime CleanTimestamp(DateTime timestamp)
        {
            return timestamp.AddTicks(-(timestamp.Ticks % TimeSpan.TicksPerSecond));
        }

        public override bool GetMinMax(out double min, out double max)
        {
            if (_tokenData == null || _tokenData.Count == 0)
            {
                min = 0;
                max = 1000;
                return true;
            }

            var positiveValues = _tokenData.Where(x => x.Value > 0).Select(x => x.Value).ToArray();

            if (positiveValues.Length == 0)
            {
                min = 0;
                max = 1000;
                return true;
            }

            min = positiveValues.Min();
            max = positiveValues.Max();

            var range = max - min;
            if (range == 0)
            {
                range = Math.Max(max * 0.1, 100);
            }

            min = Math.Max(min - range * 0.1, 0);
            max = max + range * 0.1;

            return true;
        }

        public override void Render(DxVisualQueue visual)
        {
            try
            {
                // Проверяем все необходимые компоненты
                if (Canvas == null || Canvas.Count == 0 || DataProvider == null || DataProvider.Count == 0)
                {
                    return;
                }

                if (_tokenData == null || _tokenData.Count == 0)
                {
                    return;
                }

                // Проверяем кисти
                if (_upBrush == null || _alertBrush == null)
                {
                    InitializeBrushes();
                }

                var zeroPoint = GetY(0.0);
                var width = Math.Max(Canvas.ColumnWidth * 0.8, 2);
                int renderedCount = 0;
                int alertCount = 0;


                // Debug: показываем времена для диагностики
                if (_tokenData.Count > 0 && Canvas.Count > 0)
                {
                    var firstToken = _tokenData[0];
                    var lastToken = _tokenData[_tokenData.Count - 1];

                    var firstCandle = DataProvider.GetRawCluster(Canvas.GetIndex(0));
                    var lastCandle = DataProvider.GetRawCluster(Canvas.GetIndex(Canvas.Count - 1));
                    if (firstCandle != null && lastCandle != null)
                    {
                    }
                }

                for (var i = 0; i < Canvas.Count; i++)
                {
                    try
                    {
                        var candleIndex = Canvas.GetIndex(i);
                        if (candleIndex < 0 || candleIndex >= DataProvider.Count) continue;

                        var candle = DataProvider.GetRawCluster(candleIndex);
                        if (candle == null) continue;

                        var candleTime = CleanTimestamp(candle.Time);

                        // Ищем токен данные для этой свечи
                        var tokenItem = _tokenData.FirstOrDefault(token =>
                        {
                            var tokenStart = token.Time;
                            var tokenEnd = tokenStart.AddSeconds(15);
                            return candleTime >= tokenStart && candleTime < tokenEnd;
                        });

                        // Debug: логируем первые 3 сопоставления
                        if (i < 3)
                        {
                            var found = tokenItem != null ? "✓" : "✗";
                        }

                        if (tokenItem != null && tokenItem.Value > 0)
                        {
                            var x = Canvas.GetX(candleIndex);
                            var y = GetY(tokenItem.Value);
                            var height = Math.Abs(zeroPoint - y);

                            // Проверяем валидность координат
                            if (double.IsNaN(x) || double.IsNaN(y) || double.IsInfinity(x) || double.IsInfinity(y))
                            {
                                continue;
                            }

                            var rect = new Rect(x - width / 2.0, Math.Min(y, zeroPoint), width, Math.Max(height, 1));

                            XBrush brushToUse = null;
                            bool isAlert = tokenItem.Value >= AlertThreshold;

                            if (isAlert)
                            {
                                brushToUse = _alertBrush ?? _upBrush;
                                alertCount++;

                                if (EnableAlerts && alertCount == 1)
                                {
                                }

                                if (ShowTriangles)
                                {
                                    DrawTriangleAlert(visual, candleIndex, tokenItem.Value);
                                }
                            }
                            else
                            {
                                brushToUse = _upBrush;
                            }

                            if (brushToUse != null && visual != null)
                            {
                                visual.FillRectangle(brushToUse, rect);
                                renderedCount++;
                            }
                        }
                    }
                    catch (Exception ex)
                    {
                    }
                }

            }
            catch (Exception ex)
            {
            }
        }

        private void DrawTriangleAlert(DxVisualQueue visual, int candleIndex, double tokenValue)
        {
            try
            {
                var candle = DataProvider.GetRawCluster(candleIndex);
                if (candle == null) return;

                double triangleX = Canvas.GetX(candleIndex);
                double triangleY = GetY(tokenValue + TriangleOffset / 10.0);

                if (double.IsNaN(triangleX) || double.IsNaN(triangleY) || double.IsInfinity(triangleX) || double.IsInfinity(triangleY))
                {
                    return;
                }

                double triangleSize = TriangleBaseSize;

                var trianglePoints = new Point[3];
                trianglePoints[0] = new Point(triangleX, triangleY - triangleSize); // Верх
                trianglePoints[1] = new Point(triangleX - triangleSize * 0.866, triangleY); // Лево
                trianglePoints[2] = new Point(triangleX + triangleSize * 0.866, triangleY); // Право

                visual.FillPolygon(_triangleBrush, trianglePoints);
                visual.DrawPolygon(_trianglePen, trianglePoints);

            }
            catch (Exception ex)
            {
            }
        }

        // Очистка ресурсов при удалении индикатора
        ~TokenAnalyticsIndicator()
        {
            CleanupResources();
        }

        private void CleanupResources()
        {
            try
            {
                _updateTimer?.Dispose();
                _updateTimer = null;
                _httpClient?.Dispose();
                _httpClient = null;
            }
            catch (Exception ex)
            {
            }
        }
    }
}