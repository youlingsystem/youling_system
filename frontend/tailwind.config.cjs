module.exports = {
  content: ["./index.html", "./src/**/*.{vue,js}"],
  theme: {
    extend: {
      colors: {
        ink: {
          950: "#061423",
          900: "#0b1d33",
          800: "#15304d"
        },
        accent: {
          500: "#3b82f6",
          600: "#2563eb",
          700: "#1d4ed8"
        }
      },
      boxShadow: {
        glass: "0 24px 60px rgba(7, 18, 32, 0.18)"
      },
      backdropBlur: {
        xs: "2px"
      },
      fontFamily: {
        display: ['"SF Pro Display"', '"PingFang SC"', '"Microsoft YaHei"', "sans-serif"],
        body: ['"SF Pro Text"', '"PingFang SC"', '"Microsoft YaHei"', "sans-serif"]
      }
    }
  },
  plugins: []
};
