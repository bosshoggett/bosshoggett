#!/usr/bin/env python3
"""
Dow Jones Index Priced in Gold Analysis
Enhanced version with improved error handling, performance, and visualization
Author: Sean Trewartha (Enhanced)
"""

import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import yfinance as yf
import numpy as np
import warnings
from datetime import datetime, timedelta
from typing import Tuple, Optional
import seaborn as sns

# Configure matplotlib and suppress warnings
plt.style.use('default')
sns.set_palette("husl")
warnings.filterwarnings('ignore', category=FutureWarning)

class TechnicalAnalysis:
    """Class to encapsulate technical analysis calculations"""
    
    @staticmethod
    def calculate_rsi(series: pd.Series, period: int = 14) -> pd.Series:
        """
        Calculate Relative Strength Index (RSI)
        
        Args:
            series: Price series
            period: RSI calculation period (default: 14)
            
        Returns:
            RSI values as pandas Series
        """
        delta = series.diff()
        gain = delta.where(delta > 0, 0)
        loss = -delta.where(delta < 0, 0)
        
        # Use exponential moving average for smoother RSI
        avg_gain = gain.ewm(alpha=1/period, adjust=False).mean()
        avg_loss = loss.ewm(alpha=1/period, adjust=False).mean()
        
        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))
        return rsi
    
    @staticmethod
    def calculate_macd(series: pd.Series, short: int = 12, long: int = 26, signal: int = 9) -> Tuple[pd.Series, pd.Series, pd.Series]:
        """
        Calculate MACD (Moving Average Convergence Divergence)
        
        Args:
            series: Price series
            short: Short EMA period (default: 12)
            long: Long EMA period (default: 26)
            signal: Signal line EMA period (default: 9)
            
        Returns:
            Tuple of (MACD line, Signal line, Histogram)
        """
        ema_short = series.ewm(span=short, adjust=False).mean()
        ema_long = series.ewm(span=long, adjust=False).mean()
        macd = ema_short - ema_long
        signal_line = macd.ewm(span=signal, adjust=False).mean()
        histogram = macd - signal_line
        return macd, signal_line, histogram
    
    @staticmethod
    def calculate_bollinger_bands(series: pd.Series, period: int = 20, std_dev: int = 2) -> Tuple[pd.Series, pd.Series, pd.Series]:
        """
        Calculate Bollinger Bands
        
        Args:
            series: Price series
            period: Moving average period (default: 20)
            std_dev: Standard deviation multiplier (default: 2)
            
        Returns:
            Tuple of (Upper band, Middle band, Lower band)
        """
        middle = series.rolling(window=period).mean()
        std = series.rolling(window=period).std()
        upper = middle + (std * std_dev)
        lower = middle - (std * std_dev)
        return upper, middle, lower

class DataDownloader:
    """Class to handle data downloading and preprocessing"""
    
    @staticmethod
    def download_financial_data(tickers: dict, start_date: str = "2005-01-01", end_date: str = "2025-12-31") -> dict:
        """
        Download financial data from Yahoo Finance
        
        Args:
            tickers: Dictionary of {name: ticker_symbol}
            start_date: Start date for data download
            end_date: End date for data download
            
        Returns:
            Dictionary of downloaded dataframes
        """
        data = {}
        
        for name, ticker in tickers.items():
            try:
                print(f"📊 Downloading {name} ({ticker})...")
                df = yf.download(
                    tickers=ticker, 
                    start=start_date, 
                    end=end_date, 
                    progress=False, 
                    auto_adjust=True
                )
                
                if df.empty:
                    print(f"⚠️  Warning: No data received for {name}")
                    continue
                
                # Handle MultiIndex columns
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = ['_'.join(col).strip() if isinstance(col, tuple) else col for col in df.columns]
                
                # Extract close price
                close_cols = [col for col in df.columns if "Close" in col]
                if close_cols:
                    data[name] = df[close_cols[0]].rename(name)
                    print(f"✅ Successfully downloaded {name}: {len(data[name])} data points")
                else:
                    print(f"❌ No Close price found for {name}")
                    
            except Exception as e:
                print(f"❌ Error downloading {name}: {str(e)}")
                
        return data

class FinancialAnalyzer:
    """Main class for financial analysis and visualization"""
    
    def __init__(self):
        self.data = {}
        self.df = pd.DataFrame()
        self.technical = TechnicalAnalysis()
        
    def load_data(self, start_date: str = "2005-01-01") -> bool:
        """Load financial data"""
        tickers = {
            "Gold_Futures_USD": "GC=F",
            "DOW": "^DJI"
        }
        
        downloader = DataDownloader()
        self.data = downloader.download_financial_data(tickers, start_date)
        
        if len(self.data) < 2:
            print("❌ Failed to download required data.")
            return False
            
        return True
    
    def preprocess_data(self) -> None:
        """Preprocess and combine data"""
        print("🔄 Processing data...")
        
        # Combine data by date
        self.df = pd.DataFrame(self.data)
        self.df = self.df.dropna()
        
        # Calculate DOW priced in Gold
        self.df["DOW_in_Gold"] = self.df["DOW"] / self.df["Gold_Futures_USD"]
        
        # Calculate moving averages
        self.df["DOW_in_Gold_SMA20"] = self.df["DOW_in_Gold"].rolling(window=20).mean()
        self.df["DOW_in_Gold_SMA50"] = self.df["DOW_in_Gold"].rolling(window=50).mean()
        self.df["DOW_in_Gold_SMA200"] = self.df["DOW_in_Gold"].rolling(window=200).mean()
        
        # Calculate Bollinger Bands
        bb_upper, bb_middle, bb_lower = self.technical.calculate_bollinger_bands(self.df["DOW_in_Gold"])
        self.df["BB_Upper"] = bb_upper
        self.df["BB_Middle"] = bb_middle
        self.df["BB_Lower"] = bb_lower
        
        print(f"✅ Data processed: {len(self.df)} data points from {self.df.index.min().date()} to {self.df.index.max().date()}")
    
    def calculate_indicators(self) -> None:
        """Calculate technical indicators"""
        print("📈 Calculating technical indicators...")
        
        # Resample to weekly data for indicators
        df_weekly = self.df["DOW_in_Gold"].resample("W").last().dropna()
        
        # Calculate RSI with smoothing
        rsi_raw = self.technical.calculate_rsi(df_weekly, period=14)
        rsi_smoothed = rsi_raw.rolling(window=3).mean()  # 3-week smoothing
        self.df["RSI_14W"] = rsi_smoothed.reindex(self.df.index, method="ffill")
        
        # Calculate MACD
        macd, signal, hist = self.technical.calculate_macd(df_weekly)
        self.df["MACD"] = macd.reindex(self.df.index, method="ffill")
        self.df["MACD_Signal"] = signal.reindex(self.df.index, method="ffill")
        self.df["MACD_Hist"] = hist.reindex(self.df.index, method="ffill")
        
        # Calculate momentum indicator
        self.df["Momentum_20"] = self.df["DOW_in_Gold"].pct_change(periods=20) * 100
        
        print("✅ Technical indicators calculated")
    
    def generate_signals(self) -> None:
        """Generate trading signals based on technical indicators"""
        print("🎯 Generating trading signals...")
        
        # RSI signals
        self.df["RSI_Oversold"] = self.df["RSI_14W"] < 30
        self.df["RSI_Overbought"] = self.df["RSI_14W"] > 70
        
        # MACD signals
        self.df["MACD_Bullish"] = (self.df["MACD"] > self.df["MACD_Signal"]) & (self.df["MACD"].shift(1) <= self.df["MACD_Signal"].shift(1))
        self.df["MACD_Bearish"] = (self.df["MACD"] < self.df["MACD_Signal"]) & (self.df["MACD"].shift(1) >= self.df["MACD_Signal"].shift(1))
        
        # Moving average signals
        self.df["Golden_Cross"] = (self.df["DOW_in_Gold_SMA50"] > self.df["DOW_in_Gold_SMA200"]) & (self.df["DOW_in_Gold_SMA50"].shift(1) <= self.df["DOW_in_Gold_SMA200"].shift(1))
        self.df["Death_Cross"] = (self.df["DOW_in_Gold_SMA50"] < self.df["DOW_in_Gold_SMA200"]) & (self.df["DOW_in_Gold_SMA50"].shift(1) >= self.df["DOW_in_Gold_SMA200"].shift(1))
        
        print("✅ Trading signals generated")
    
    def create_visualization(self) -> None:
        """Create enhanced visualization"""
        print("🎨 Creating visualization...")
        
        fig = plt.figure(figsize=(16, 12))
        gs = fig.add_gridspec(4, 2, height_ratios=[3, 1, 1, 1], width_ratios=[3, 1], hspace=0.3, wspace=0.3)
        
        # Main price chart
        ax1 = fig.add_subplot(gs[0, 0])
        
        # Plot price and moving averages
        ax1.plot(self.df.index, self.df["DOW_in_Gold"], label="Dow Jones in Gold (oz)", color="#2E86AB", linewidth=1.5, alpha=0.8)
        ax1.plot(self.df.index, self.df["DOW_in_Gold_SMA20"], label="20-Day SMA", color="#A23B72", linestyle="--", alpha=0.7)
        ax1.plot(self.df.index, self.df["DOW_in_Gold_SMA50"], label="50-Day SMA", color="#F18F01", linestyle="--", alpha=0.7)
        ax1.plot(self.df.index, self.df["DOW_in_Gold_SMA200"], label="200-Day SMA", color="#C73E1D", linestyle="--", alpha=0.7)
        
        # Plot Bollinger Bands
        ax1.fill_between(self.df.index, self.df["BB_Upper"], self.df["BB_Lower"], alpha=0.1, color="gray", label="Bollinger Bands")
        ax1.plot(self.df.index, self.df["BB_Upper"], color="gray", linestyle=":", alpha=0.5)
        ax1.plot(self.df.index, self.df["BB_Lower"], color="gray", linestyle=":", alpha=0.5)
        
        # Add signal markers
        golden_crosses = self.df[self.df["Golden_Cross"]]
        death_crosses = self.df[self.df["Death_Cross"]]
        
        if not golden_crosses.empty:
            ax1.scatter(golden_crosses.index, golden_crosses["DOW_in_Gold"], color="green", marker="^", s=100, label="Golden Cross", zorder=5)
        if not death_crosses.empty:
            ax1.scatter(death_crosses.index, death_crosses["DOW_in_Gold"], color="red", marker="v", s=100, label="Death Cross", zorder=5)
        
        ax1.set_title("Dow Jones Index Priced in Gold (USD) — Enhanced Analysis by Sean Trewartha", fontsize=14, fontweight="bold")
        ax1.set_ylabel("Dow ÷ Gold (oz)", fontsize=12)
        ax1.legend(loc="upper left", fontsize=10)
        ax1.grid(True, alpha=0.3)
        
        # RSI subplot
        ax2 = fig.add_subplot(gs[1, 0], sharex=ax1)
        ax2.plot(self.df.index, self.df["RSI_14W"], label="RSI (14W)", color="#8E44AD", linewidth=1.5)
        ax2.axhline(70, color='red', linestyle='--', linewidth=1, alpha=0.7, label="Overbought (70)")
        ax2.axhline(30, color='green', linestyle='--', linewidth=1, alpha=0.7, label="Oversold (30)")
        ax2.fill_between(self.df.index, 70, 100, alpha=0.1, color="red")
        ax2.fill_between(self.df.index, 0, 30, alpha=0.1, color="green")
        ax2.set_ylabel("RSI", fontsize=12)
        ax2.set_ylim(0, 100)
        ax2.legend(fontsize=9)
        ax2.grid(True, alpha=0.3)
        
        # MACD subplot
        ax3 = fig.add_subplot(gs[2, 0], sharex=ax1)
        ax3.plot(self.df.index, self.df["MACD"], label="MACD", color="#3498DB", linewidth=1.5)
        ax3.plot(self.df.index, self.df["MACD_Signal"], label="Signal", color="#E67E22", linewidth=1.5)
        
        # Color-coded histogram
        colors = ['red' if x < 0 else 'green' for x in self.df["MACD_Hist"]]
        ax3.bar(self.df.index, self.df["MACD_Hist"], color=colors, alpha=0.3, width=1)
        ax3.axhline(0, color='black', linestyle='-', linewidth=0.5)
        ax3.set_ylabel("MACD", fontsize=12)
        ax3.legend(fontsize=9)
        ax3.grid(True, alpha=0.3)
        
        # Momentum subplot
        ax4 = fig.add_subplot(gs[3, 0], sharex=ax1)
        ax4.plot(self.df.index, self.df["Momentum_20"], label="20-Day Momentum (%)", color="#9B59B6", linewidth=1.5)
        ax4.axhline(0, color='black', linestyle='-', linewidth=0.5)
        ax4.set_ylabel("Momentum (%)", fontsize=12)
        ax4.set_xlabel("Date", fontsize=12)
        ax4.legend(fontsize=9)
        ax4.grid(True, alpha=0.3)
        
        # Statistics panel
        ax_stats = fig.add_subplot(gs[:2, 1])
        ax_stats.axis('off')
        
        # Calculate statistics
        current_price = self.df["DOW_in_Gold"].iloc[-1]
        sma20 = self.df["DOW_in_Gold_SMA20"].iloc[-1]
        sma50 = self.df["DOW_in_Gold_SMA50"].iloc[-1]
        sma200 = self.df["DOW_in_Gold_SMA200"].iloc[-1]
        current_rsi = self.df["RSI_14W"].iloc[-1]
        
        all_time_high = self.df["DOW_in_Gold"].max()
        all_time_low = self.df["DOW_in_Gold"].min()
        volatility = self.df["DOW_in_Gold"].pct_change().std() * np.sqrt(252) * 100
        
        stats_text = f"""
CURRENT STATISTICS
{'='*20}

Current Price: {current_price:.2f} oz
All-Time High: {all_time_high:.2f} oz
All-Time Low: {all_time_low:.2f} oz

MOVING AVERAGES
{'='*20}
20-Day SMA: {sma20:.2f} oz
50-Day SMA: {sma50:.2f} oz
200-Day SMA: {sma200:.2f} oz

TECHNICAL INDICATORS
{'='*20}
RSI (14W): {current_rsi:.1f}
Annualized Volatility: {volatility:.1f}%

TREND ANALYSIS
{'='*20}
Price vs 20-Day: {'Above' if current_price > sma20 else 'Below'}
Price vs 50-Day: {'Above' if current_price > sma50 else 'Below'}
Price vs 200-Day: {'Above' if current_price > sma200 else 'Below'}

Golden Crosses: {self.df['Golden_Cross'].sum()}
Death Crosses: {self.df['Death_Cross'].sum()}
        """
        
        ax_stats.text(0.05, 0.95, stats_text, transform=ax_stats.transAxes, fontsize=10, 
                     verticalalignment='top', fontfamily='monospace',
                     bbox=dict(boxstyle="round,pad=0.5", facecolor="lightgray", alpha=0.8))
        
        # Distribution histogram
        ax_hist = fig.add_subplot(gs[2:, 1])
        ax_hist.hist(self.df["DOW_in_Gold"], bins=50, alpha=0.7, color="#34495E", density=True)
        ax_hist.axvline(current_price, color="red", linestyle="--", linewidth=2, label=f"Current: {current_price:.2f}")
        ax_hist.axvline(self.df["DOW_in_Gold"].median(), color="orange", linestyle="--", linewidth=2, label=f"Median: {self.df['DOW_in_Gold'].median():.2f}")
        ax_hist.set_title("Price Distribution", fontsize=12, fontweight="bold")
        ax_hist.set_xlabel("Dow ÷ Gold (oz)", fontsize=10)
        ax_hist.set_ylabel("Density", fontsize=10)
        ax_hist.legend(fontsize=9)
        ax_hist.grid(True, alpha=0.3)
        
        # Format x-axis
        ax4.xaxis.set_major_locator(mdates.YearLocator())
        ax4.xaxis.set_major_formatter(mdates.DateFormatter('%Y'))
        ax4.xaxis.set_minor_locator(mdates.MonthLocator())
        
        # Rotate x-axis labels
        plt.setp(ax4.xaxis.get_majorticklabels(), rotation=45)
        
        plt.suptitle("Comprehensive Dow Jones in Gold Analysis", fontsize=16, fontweight="bold", y=0.98)
        plt.tight_layout()
        plt.show()
        
        print("✅ Visualization complete")
    
    def export_data(self, filename: Optional[str] = None) -> None:
        """Export data to CSV"""
        if filename is None:
            filename = f"dow_in_gold_analysis_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        
        try:
            self.df.to_csv(filename)
            print(f"📊 Data exported to {filename}")
        except Exception as e:
            print(f"❌ Error exporting data: {str(e)}")
    
    def print_summary(self) -> None:
        """Print analysis summary"""
        print("\n" + "="*60)
        print("📊 DOW JONES IN GOLD ANALYSIS SUMMARY")
        print("="*60)
        
        current_price = self.df["DOW_in_Gold"].iloc[-1]
        current_rsi = self.df["RSI_14W"].iloc[-1]
        
        print(f"📈 Current Dow/Gold Ratio: {current_price:.2f} oz")
        print(f"📊 Current RSI: {current_rsi:.1f}")
        
        # Trend analysis
        if current_price > self.df["DOW_in_Gold_SMA200"].iloc[-1]:
            print("📈 Long-term trend: BULLISH (Above 200-day SMA)")
        else:
            print("📉 Long-term trend: BEARISH (Below 200-day SMA)")
        
        # RSI analysis
        if current_rsi > 70:
            print("⚠️  RSI Signal: OVERBOUGHT")
        elif current_rsi < 30:
            print("💡 RSI Signal: OVERSOLD")
        else:
            print("😐 RSI Signal: NEUTRAL")
        
        print("="*60)

def main():
    """Main execution function"""
    print("🚀 Starting Enhanced Dow Jones in Gold Analysis")
    print("="*50)
    
    analyzer = FinancialAnalyzer()
    
    # Load and process data
    if not analyzer.load_data():
        return
    
    analyzer.preprocess_data()
    analyzer.calculate_indicators()
    analyzer.generate_signals()
    
    # Create visualization
    analyzer.create_visualization()
    
    # Print summary
    analyzer.print_summary()
    
    # Optional: Export data
    export_choice = input("\n💾 Export data to CSV? (y/n): ").lower()
    if export_choice == 'y':
        analyzer.export_data()
    
    print("\n✅ Analysis complete!")

if __name__ == "__main__":
    main()