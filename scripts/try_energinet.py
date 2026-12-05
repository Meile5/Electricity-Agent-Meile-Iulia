from price_agent.energinet import get_prices

prices = get_prices("DK1", "today")
print(len(prices), prices[0], prices[-1])