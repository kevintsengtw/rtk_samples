using AwesomeAssertions;
using Practice.Core;

namespace Practice.Core.Tests;

public class TemperatureConverterTests
{
    private readonly TemperatureConverter _sut = new();

    [Fact]
    public void CelsiusToFahrenheit_輸入常見攝氏溫度_應回傳正確華氏溫度()
    {
        // Arrange
        var inputs = new[] { -40d, 0d, 100d };
        var expected = new[] { -40d, 32d, 212d };

        // Act
        var results = inputs.Select(_sut.CelsiusToFahrenheit).ToArray();

        // Assert
        results.Should().BeEquivalentTo(expected, options => options.WithStrictOrdering());
    }

    [Fact]
    public void CelsiusToFahrenheit_輸入NaN_應回傳NaN()
    {
        // Arrange
        var celsius = double.NaN;

        // Act
        var result = _sut.CelsiusToFahrenheit(celsius);

        // Assert
        result.Should().BeNaN();
    }

    [Fact]
    public void FahrenheitToCelsius_輸入常見華氏溫度_應回傳正確攝氏溫度()
    {
        // Arrange
        var inputs = new[] { -40d, 32d, 212d };
        var expected = new[] { -40d, 0d, 100d };

        // Act
        var results = inputs.Select(_sut.FahrenheitToCelsius).ToArray();

        // Assert
        results.Should().BeEquivalentTo(expected, options => options.WithStrictOrdering());
    }

    [Fact]
    public void FahrenheitToCelsius_輸入NaN_應回傳NaN()
    {
        // Arrange
        var fahrenheit = double.NaN;

        // Act
        var result = _sut.FahrenheitToCelsius(fahrenheit);

        // Assert
        result.Should().BeNaN();
    }

    [Theory]
    [InlineData(-273.15, 0)]
    [InlineData(25, 298.15)]
    public void CelsiusToKelvin_輸入有效攝氏溫度_應回傳正確克氏溫度(double celsius, double expected)
    {
        // Arrange

        // Act
        var result = _sut.CelsiusToKelvin(celsius);

        // Assert
        result.Should().BeApproximately(expected, 0.0001);
    }

    [Fact]
    public void CelsiusToKelvin_輸入低於負273點15度_應拋出ArgumentException()
    {
        // Arrange
        var celsius = -273.151;

        // Act
        Action act = () => _sut.CelsiusToKelvin(celsius);

        // Assert
        act.Should().Throw<ArgumentException>().WithMessage("Temperature cannot be below absolute zero (-273.15°C)");
    }

    [Theory]
    [InlineData(0, -273.15)]
    [InlineData(273.15, 0)]
    public void KelvinToCelsius_輸入非負克氏溫度_應回傳正確攝氏溫度(double kelvin, double expected)
    {
        // Arrange

        // Act
        var result = _sut.KelvinToCelsius(kelvin);

        // Assert
        result.Should().BeApproximately(expected, 0.0001);
    }

    [Fact]
    public void KelvinToCelsius_輸入負克氏溫度_應拋出ArgumentException()
    {
        // Arrange
        var kelvin = -0.0001;

        // Act
        Action act = () => _sut.KelvinToCelsius(kelvin);

        // Assert
        act.Should().Throw<ArgumentException>().WithMessage("Kelvin temperature cannot be negative");
    }

    [Fact]
    public void IsBelowFreezing_輸入低於0度攝氏_應回傳true()
    {
        // Arrange
        var inputs = new[] { -0.1d, -50d };

        // Act
        var results = inputs.Select(_sut.IsBelowFreezing).ToArray();

        // Assert
        results.Should().OnlyContain(result => result);
    }

    [Fact]
    public void IsBelowFreezing_輸入等於或高於0度攝氏_應回傳false()
    {
        // Arrange
        var inputs = new[] { 0d, 10d, double.NaN };

        // Act
        var results = inputs.Select(_sut.IsBelowFreezing).ToArray();

        // Assert
        results.Should().OnlyContain(result => !result);
    }

    [Fact]
    public void IsAboveBoiling_輸入高於100度攝氏_應回傳true()
    {
        // Arrange
        var inputs = new[] { 100.1d, 250d };

        // Act
        var results = inputs.Select(_sut.IsAboveBoiling).ToArray();

        // Assert
        results.Should().OnlyContain(result => result);
    }

    [Fact]
    public void IsAboveBoiling_輸入等於或低於100度攝氏_應回傳false()
    {
        // Arrange
        var inputs = new[] { 100d, 10d, double.NaN };

        // Act
        var results = inputs.Select(_sut.IsAboveBoiling).ToArray();

        // Assert
        results.Should().OnlyContain(result => !result);
    }

    [Fact]
    public void GetTemperatureLevel_輸入各區間溫度_應回傳對應等級描述()
    {
        // Arrange
        var scenarios = new (double Celsius, string Expected)[]
        {
            (-30, "極寒"),
            (-10, "寒冷"),
            (10, "涼爽"),
            (20, "舒適"),
            (30, "炎熱"),
            (40, "酷熱"),
            (double.NaN, "酷熱")
        };
        var expected = scenarios.Select(scenario => scenario.Expected).ToArray();

        // Act
        var results = scenarios
            .Select(scenario => _sut.GetTemperatureLevel(scenario.Celsius))
            .ToArray();

        // Assert
        results.Should().BeEquivalentTo(expected, options => options.WithStrictOrdering());
    }
}
