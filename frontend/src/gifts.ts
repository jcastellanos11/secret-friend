export const giftGroups = {
  sweets: {donut: "🍩", chocolate: "🍫", cupcake: "🧁", cookie: "🍪", candy: "🍬", lollipop: "🍭", cake: "🍰", iceCream: "🍦"},
  drinks: {coffee: "☕", beer: "🍺", wine: "🍷", bubbleTea: "🧋", tea: "🍵", soda: "🥤", juice: "🧃", milk: "🥛"},
  food: {pizza: "🍕", burger: "🍔", fries: "🍟", croissant: "🥐", taco: "🌮", popcorn: "🍿", strawberry: "🍓", orange: "🍊"},
  other: {cigarette: "🚬", sunflower: "🌻", teddy: "🧸", letter: "💌", clover: "🍀", heart: "❤️", star: "⭐", gift: "🎁"},
};

export const gifts = {...giftGroups.sweets, ...giftGroups.drinks, ...giftGroups.food, ...giftGroups.other};
export type Sweet = keyof typeof gifts;
